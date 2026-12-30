"""M3-07 & M3-08: Versioned LLM adapter with timeout, bounded retry, tool allowlist & offline fallback."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.adapters.llm.provider import LLMNotConfigured, LLMProviderError, StructuredOutputProvider
from app.services.m3.security import enforce_tool_allowlist
from app.services.m3.telemetry import redact_pii

logger = logging.getLogger("urbannexa.m3.llm")
T = TypeVar("T", bound=BaseModel)

REGISTRY_PATH = Path(__file__).resolve().parents[2] / "prompts" / "m3_registry.json"


def load_m3_registry() -> dict:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


class HardenedM3LLMAdapter:
    """Wraps StructuredOutputProvider with prompt versioning, bounded retry, redaction & offline mode."""

    def __init__(
        self,
        provider: StructuredOutputProvider | None,
        *,
        max_retries: int = 2,
        backoff_sec: float = 0.2,
    ):
        self.provider = provider
        self.max_retries = max_retries
        self.backoff_sec = backoff_sec
        self.registry = load_m3_registry()

    @property
    def is_configured(self) -> bool:
        return self.provider is not None and getattr(self.provider, "model_name", "not-configured") != "not-configured"

    @property
    def assistant_mode(self) -> str:
        if getattr(self.provider, "local_qwen", False):
            return "qwen_compatible"
        if not self.is_configured:
            return "local_fallback"
        base_url = getattr(self.provider, "base_url", "")
        return "gemini_compatible" if "generativelanguage" in base_url else "openai_compatible"

    def run_structured(
        self,
        prompt_id: str,
        system_prompt: str,
        user_payload: str,
        output_model: type[T],
    ) -> tuple[T | None, str, int, int]:
        """Execute a schema-validated JSON call with bounded retries; returns (result_or_none, version, in_tok, out_tok)."""
        prompt_meta = self.registry["prompts"].get(prompt_id, {"version": "1.0.0"})
        version = f"{self.registry['registry_version']}:{prompt_id}@{prompt_meta['version']}"
        if not self.is_configured or self.provider is None:
            return None, version, 0, 0

        in_tokens = max(1, (len(system_prompt) + len(user_payload)) // 4)
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                raw = self.provider.generate_json(
                    system_prompt=system_prompt,
                    user_prompt=user_payload,
                    schema=output_model.model_json_schema(),
                )
                parsed = output_model.model_validate(raw)
                out_tokens = max(1, len(json.dumps(raw, ensure_ascii=False)) // 4)
                return parsed, version, in_tokens, out_tokens
            except (LLMNotConfigured, ValidationError) as err:
                # Non-transient: fail closed to deterministic fallback immediately
                logger.warning("M3 LLM non-transient error prompt=%s err=%s", version, redact_pii(str(err)))
                return None, version, in_tokens, 0
            except LLMProviderError as err:
                last_err = err
                if attempt < self.max_retries:
                    time.sleep(self.backoff_sec * (attempt + 1))
        logger.warning("M3 LLM exhausted retries prompt=%s err=%s", version, redact_pii(str(last_err)))
        return None, version, in_tokens, 0

    def validate_tool_invocation(self, tool_name: str, params: dict, *, actor_user_id: str | None) -> None:
        enforce_tool_allowlist(tool_name, params, actor_user_id=actor_user_id)
