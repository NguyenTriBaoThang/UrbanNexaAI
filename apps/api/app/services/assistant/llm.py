"""One tool-calling request, with its cost recorded and the errors a visitor can do something about told apart."""

from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from threading import Lock
from types import SimpleNamespace

import openai
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.trip.llm import LocalQwen, chat_client

logger = logging.getLogger(__name__)
HEDGE_S = 4.0  # a model silent for this long gets the spare one running next to it


class AssistantError(Exception):
    """Shown to the visitor in both languages. `code` tells the page what else to offer."""

    def __init__(self, code: str, vi: str, en: str):
        super().__init__(vi)
        self.code, self.vi, self.en = code, vi, en


def ai_off() -> AssistantError:
    return AssistantError("ai_off", "Trợ lý chưa được nối với AI nên chưa đọc được câu của bạn.", "The assistant is not connected to an AI yet, so it cannot read your message.")


def ai_down() -> AssistantError:
    return AssistantError("ai_down", "AI đang không trả lời. Bạn thử lại sau ít phút nhé.", "The AI is not answering right now. Please try again in a few minutes.")


def ai_busy() -> AssistantError:
    return AssistantError("ai_busy", "AI đang hết lượt trong phút này. Bạn đợi một phút rồi gửi lại nhé.", "The AI has used up its requests for this minute. Please wait a minute and send again.")


def ai_spent() -> AssistantError:
    return AssistantError("ai_busy", "AI đã dùng hết lượt của hôm nay. Bạn quay lại vào ngày mai nhé.", "The AI has used up its requests for today. Please come back tomorrow.")


class Unusable(Exception):
    """The model answered, but without the tool call it was asked for."""


FAILURES = (openai.OpenAIError, Unusable)


def _pause(errors: list[Exception], attempt: int) -> float | None:
    """Seconds to wait before asking again, None when asking again is no use."""
    if all(isinstance(error, openai.RateLimitError) for error in errors):
        waits = [float(found[1]) for error in errors if (found := re.search(r"retry in ([\d.]+)s", str(error)))]
        return min(waits) + 0.5 if waits and min(waits) <= 8 and not attempt else None
    if any(isinstance(error, Unusable) for error in errors):
        return None if attempt else 0
    again = (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError)
    if any(isinstance(error, openai.APITimeoutError) or not isinstance(error, again) for error in errors):
        return None
    return (1, 4)[attempt]


def _effort(name: str, effort: str) -> dict:
    """How long the model may think, for the models known to take the option. "minimal" is a level of Gemini's."""
    if re.match(r"gemini-([3-9]|2\.5)", name):
        return {"reasoning_effort": effort}
    return {"reasoning_effort": "low" if effort == "minimal" else effort} if re.match(r"gpt-[5-9]|o\d", name) else {}


@dataclass
class Model:
    client: openai.OpenAI
    name: str
    fallback: str = ""  # asked when `name` is overloaded, out of requests or slow
    answered: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    _lock: Lock = field(default_factory=Lock)

    @property
    def local_qwen(self) -> bool:
        return isinstance(self.client, LocalQwen)

    @property
    def chat(self):
        """The part of the OpenAI client the edit loop uses, so that its tokens are counted too."""
        return SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **request):
        if self.local_qwen and "tools" in request:
            request.update(temperature=0, max_tokens=512, extra_body={"chat_template_kwargs": {"enable_thinking": False}})
        response = self.client.chat.completions.create(**request)
        self.record(response)
        self.answered.append(request["model"])
        return response

    def record(self, response) -> None:
        if usage := getattr(response, "usage", None):
            with self._lock:  # days of one trip are vetted at the same time
                self.tokens_in += usage.prompt_tokens or 0
                # Thinking tokens are billed as output but missing from completion_tokens on some providers.
                self.tokens_out += max((usage.total_tokens or 0) - (usage.prompt_tokens or 0), usage.completion_tokens or 0)

    def call(self, system: str, user: str, tools: list[dict], only: str | None = None, *, effort: str = "medium") -> tuple[str, dict]:
        """(tool name, arguments). Plain text comes back as the tool "text"."""
        def ask(name: str) -> tuple[str, str, dict]:
            response = self.client.chat.completions.create(
                model=name, tools=tools, tool_choice={"type": "function", "function": {"name": only}} if only else "required",
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **_effort(name, effort),
            )
            self.record(response)
            message = response.choices[0].message if response.choices else None
            for tool in (message.tool_calls if message else None) or []:
                try:
                    arguments = json.loads(tool.function.arguments or "{}")
                except json.JSONDecodeError:
                    continue
                if isinstance(arguments, dict):
                    return name, tool.function.name, arguments
            if message and message.content and not only:
                return name, "text", {"tra_loi": message.content}
            raise Unusable(response.choices[0].finish_reason if response.choices else "no choices")

        tries = 2 if self.fallback else 3  # a crowded provider answers 503 for a few seconds, so the last try waits longer
        for attempt in range(tries):
            answer, errors = self._first(ask)
            if answer:
                self.answered.append(answer[0])
                return answer[1:]
            for error in errors:
                logger.warning("model call failed: %s %s", type(error).__name__, error if isinstance(error, Unusable) else getattr(error, "status_code", ""))
            pause = _pause(errors, attempt) if attempt + 1 < tries else None
            if pause is None:
                break
            time.sleep(pause)
        if all(isinstance(error, openai.RateLimitError) for error in errors):
            raise ai_spent() if all("per day" in str(error).lower() for error in errors) else ai_busy()
        raise ai_down()

    def _first(self, ask) -> tuple[tuple[str, str, dict] | None, list[Exception]]:
        """The first usable answer. The spare model starts when the main one fails or is slow, and a main request
        that hangs is sent once more when the spare model does not help either."""
        errors: list[Exception] = []
        if not self.fallback:
            try:
                return ask(self.name), errors
            except FAILURES as error:
                return None, [error]
        pool = ThreadPoolExecutor(3)
        try:
            main = pool.submit(ask, self.name)
            running, more = {main}, [self.fallback, self.name]
            while running or more:
                done, running = wait(running, HEDGE_S if more else None, FIRST_COMPLETED)
                for run in done:
                    try:
                        return run.result(), errors
                    except FAILURES as error:
                        errors.append(error)
                if more and (len(more) == 2 or main in running):
                    running.add(pool.submit(ask, more.pop(0)))
                else:
                    more = []
            return None, errors
        finally:
            pool.shutdown(wait=False)  # the slower requests end on their own


def connect(db: Session) -> Model:
    found = chat_client(db)
    if found is None:
        raise ai_off()
    client, name = found
    if isinstance(client, LocalQwen):
        return Model(client, name)  # no cloud model override, retry or hedge
    name = settings.assistant_model or name
    spare = settings.assistant_fallback_model
    return Model(client.with_options(timeout=30.0), name, spare if spare != name else "")
