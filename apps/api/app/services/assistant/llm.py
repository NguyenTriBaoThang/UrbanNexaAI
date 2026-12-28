"""One tool-calling request, with its cost recorded and the errors a visitor can do something about told apart."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from threading import Lock
from types import SimpleNamespace

import openai
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.trip.llm import chat_client

logger = logging.getLogger(__name__)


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


@dataclass
class Model:
    client: openai.OpenAI
    name: str
    tokens_in: int = 0
    tokens_out: int = 0
    _lock: Lock = field(default_factory=Lock)

    @property
    def chat(self):
        """The part of the OpenAI client the edit loop uses, so that its tokens are counted too."""
        return SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **request):
        response = self.client.chat.completions.create(**request)
        self.record(response)
        return response

    def record(self, response) -> None:
        if usage := getattr(response, "usage", None):
            with self._lock:  # days of one trip are vetted at the same time
                self.tokens_in += usage.prompt_tokens or 0
                # Thinking tokens are billed as output but missing from completion_tokens on some providers.
                self.tokens_out += max((usage.total_tokens or 0) - (usage.prompt_tokens or 0), usage.completion_tokens or 0)

    def call(self, system: str, user: str, tools: list[dict], only: str | None = None) -> tuple[str, dict]:
        """(tool name, arguments). Plain text comes back as the tool "text"."""
        # Picking places needs some thought; only models known to take the option receive it.
        extra = {"reasoning_effort": "medium"} if re.match(r"gemini-([3-9]|2\.5)|gpt-[5-9]|o\d", self.name) else {}
        choice = {"type": "function", "function": {"name": only}} if only else "required"
        for attempt in range(3):  # a crowded provider answers 503 for a few seconds, so the last try waits longer
            try:
                response = self._create(
                    model=self.name, tools=tools, tool_choice=choice,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **extra,
                )
            except openai.RateLimitError as error:
                wait = re.search(r"retry in ([\d.]+)s", str(error))
                if attempt or not wait or float(wait[1]) > 8:
                    raise ai_busy() from error
                time.sleep(float(wait[1]) + 0.5)
                continue
            except (openai.APIConnectionError, openai.InternalServerError) as error:  # timeouts included
                logger.warning("model call failed: %s %s", type(error).__name__, getattr(error, "status_code", ""))
                if attempt == 2 or isinstance(error, openai.APITimeoutError):
                    raise ai_down() from error
                time.sleep((1, 4)[attempt])
                continue
            except openai.OpenAIError as error:
                logger.warning("model call refused: %s %s", type(error).__name__, getattr(error, "status_code", ""))
                raise ai_down() from error
            message = response.choices[0].message if response.choices else None
            for tool in (message.tool_calls if message else None) or []:
                try:
                    arguments = json.loads(tool.function.arguments or "{}")
                except json.JSONDecodeError:
                    continue
                if isinstance(arguments, dict):
                    return tool.function.name, arguments
            if message and message.content and not only:
                return "text", {"tra_loi": message.content}
            logger.warning("model call gave no usable tool call: %s", response.choices[0].finish_reason if response.choices else "no choices")
            if attempt:
                break
        raise ai_down()


def connect(db: Session) -> Model:
    found = chat_client(db)
    if found is None:
        raise ai_off()
    client, name = found
    return Model(client.with_options(timeout=45.0), settings.assistant_model or name)
