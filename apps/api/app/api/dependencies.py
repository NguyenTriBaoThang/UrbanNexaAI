from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from app.adapters.llm.provider import (
    QWEN_MODEL,
    NotConfiguredLLMProvider,
    OpenAICompatibleLLMProvider,
    StructuredOutputProvider,
)
from app.core.config import Settings, get_settings, settings
from app.core.request_context import current_request_id
from app.db.session import get_db
from app.services.integration_config import (
    IntegrationSecretConfigurationError,
    resolve_integration_value,
)
from app.services.planner_service import PlannerService


@dataclass(frozen=True, slots=True)
class PaginationParams:
    """Validated limit/offset/cursor query contract matching docs/API_CONTRACT.md."""

    limit: int
    offset: int
    cursor: str | None = None


def get_app_settings() -> Settings:
    return get_settings()


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or current_request_id.get() or ""


def get_pagination(
    limit: int = Query(default=20, ge=1, le=100, description="Page size (1-100)."),
    offset: int = Query(default=0, ge=0, description="Zero-based row offset."),
    cursor: str | None = Query(default=None, max_length=128, description="Optional opaque keyset cursor."),
) -> PaginationParams:
    return PaginationParams(limit=limit, offset=offset, cursor=cursor)


def get_planner_service(db: Annotated[Session, Depends(get_db)]) -> PlannerService:
    return PlannerService(db)


@dataclass(frozen=True, slots=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    local_qwen: bool = False


def resolve_llm_config(db: Session) -> LLMConfig | None:
    """Resolve only the selected provider. Local inference never reads a cloud credential."""
    try:
        selected = (resolve_integration_value(db, "ai", "provider") or settings.llm_provider).strip().lower()
    except IntegrationSecretConfigurationError:
        return None
    if selected == "qwen":
        # The SDK requires a non-empty key. The host and model are never supplied by a request.
        return LLMConfig("local", f"http://127.0.0.1:{settings.qwen_port}/v1", QWEN_MODEL, local_qwen=True)
    if selected == "gemini":
        key_name, base_name, model_name = "gemini_api_key", "gemini_base_url", "gemini_model"
    elif selected == "openai":
        key_name, base_name, model_name = "openai_api_key", "openai_base_url", "openai_model"
    else:
        return None
    try:
        api_key = resolve_integration_value(db, "ai", key_name)
        base_url = resolve_integration_value(db, "ai", base_name)
        model = resolve_integration_value(db, "ai", model_name)
    except IntegrationSecretConfigurationError:
        return None
    if not api_key or not base_url or not model:
        return None
    return LLMConfig(api_key.strip(), base_url.strip(), model.strip())


def get_llm_provider(db: Annotated[Session, Depends(get_db)]) -> StructuredOutputProvider:
    config = resolve_llm_config(db)
    if config is None:
        return NotConfiguredLLMProvider()
    return OpenAICompatibleLLMProvider(
        api_key=config.api_key,
        model_name=config.model,
        base_url=config.base_url,
        timeout_seconds=settings.qwen_timeout_seconds if config.local_qwen else settings.openai_timeout_seconds,
        local_qwen=config.local_qwen,
    )
