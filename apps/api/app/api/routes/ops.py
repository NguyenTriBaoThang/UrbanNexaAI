from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.api.guards import require
from app.api.permissions import P
from app.core.config import settings
from app.core.feature_flags import describe_feature_flags, feature_flags_snapshot
from app.core.logging import sanitize_log_payload
from app.core.observability import metrics_registry
from app.models.entities import Event, Experience, ExperienceSlot, NotificationDelivery, OpsJobRun, Provider, User
from app.services.rate_limit import _redis

router = APIRouter(prefix="/api/ops", tags=["operations"], dependencies=[Depends(require(P.OPS_READ))])


@router.get("/status")
def operations_status(db: Session = Depends(get_db)) -> dict:
    counts = dict(db.execute(select(NotificationDelivery.status, func.count()).group_by(NotificationDelivery.status)).all())
    try:
        heartbeat = _redis().get("urbannexa:worker:notification_outbox")
        worker = {"status": "running", "last_seen": heartbeat} if heartbeat else {"status": "unknown", "last_seen": None}
    except Exception:
        worker = {"status": "unreachable", "last_seen": None}
    latest = db.scalar(select(OpsJobRun).where(OpsJobRun.job_name == "notification_outbox").order_by(OpsJobRun.started_at.desc()).limit(1))
    active_events = db.scalar(select(func.count()).select_from(Event).where(Event.status == "active")) or 0
    now = datetime.now(timezone.utc)
    future_open_slots = db.scalar(
        select(func.count()).select_from(ExperienceSlot).join(Experience).join(Provider).where(
            ExperienceSlot.status == "open", ExperienceSlot.start_at > now,
            Experience.verification_status == "verified", Provider.is_active.is_(True),
        )
    )
    active_account = select(User.id).where(
        User.provider_id == Provider.id, User.role == "provider", User.is_active.is_(True)
    ).exists()
    missing_accounts = db.scalar(
        select(func.count(func.distinct(Provider.id))).select_from(Provider).join(Experience).where(
            Provider.is_active.is_(True), Experience.verification_status == "verified", ~active_account,
        )
    )
    telemetry = metrics_registry.snapshot(window_seconds=900)
    return {
        "generated_at": now,
        "future_open_slots": future_open_slots,
        "providers_without_active_account": missing_accounts,
        "notifications": {key: counts.get(key, 0) for key in ("queued", "sending", "retry", "sent", "failed")},
        "worker": worker,
        "last_job": ({"status": latest.status, "started_at": latest.started_at, "finished_at": latest.finished_at,
                      "processed_count": latest.processed_count, "error_summary": latest.error_summary} if latest else None),
        "active_events": active_events,
        "channels": {"email_enabled": settings.email_is_configured, "webpush_enabled": settings.web_push_is_configured},
        "rate_limit_enabled": settings.rate_limit_enabled,
        "telemetry": {
            "window_seconds": telemetry["window_seconds"],
            "requests": telemetry["requests"],
            "p95_ms": telemetry["latency_ms"]["p95"],
            "server_error_rate": telemetry["server_error_rate"],
        },
    }


@router.get("/jobs")
def operations_jobs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(OpsJobRun).order_by(OpsJobRun.started_at.desc()).limit(limit)).all()
    return [{"id": row.id, "job_name": row.job_name, "status": row.status, "started_at": row.started_at,
             "finished_at": row.finished_at, "processed_count": row.processed_count,
             "error_summary": row.error_summary} for row in rows]


@router.get("/events")
def operations_events(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Event).order_by(Event.created_at.desc()).limit(limit)).all()
    return [{"id": row.id, "event_type": row.event_type, "target_type": row.target_type,
             "target_id": row.target_id, "status": row.status, "valid_until": row.valid_until,
             "metadata": row.event_metadata, "created_at": row.created_at} for row in rows]


@router.get("/notifications")
def operations_notifications(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(NotificationDelivery).order_by(NotificationDelivery.created_at.desc()).limit(limit)).all()
    # Deliberately omit recipient email and message body from monitoring responses.
    return [{"id": row.id, "idempotency_key": row.idempotency_key, "channel": row.channel,
             "booking_id": row.booking_id, "event_id": row.event_id, "subject": row.subject,
             "status": row.status, "attempts": row.attempts, "available_at": row.available_at,
             "sent_at": row.sent_at, "last_error": row.last_error, "created_at": row.created_at} for row in rows]


@router.get("/metrics")
def operations_metrics(window_seconds: int = Query(default=900, ge=60, le=86400)) -> dict:
    """Return sliding-window latency percentiles (p50/p95/p99), error rates, and M0-M5 breakdown."""
    return metrics_registry.snapshot(window_seconds=window_seconds)


@router.get("/metrics/prometheus")
def operations_metrics_prometheus(window_seconds: int = Query(default=900, ge=60, le=86400)) -> Response:
    """Expose Prometheus text exposition format for Grafana/Alertmanager scraping."""
    body = metrics_registry.render_prometheus(window_seconds=window_seconds)
    return Response(content=body, media_type="text/plain; version=0.0.4")


@router.get("/observability/sample")
def operations_observability_sample() -> dict:
    """Return redacted sample telemetry record, PII privacy posture, and retention schedule."""
    raw_example = {
        "request_id": "req-sample-001",
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "module": "M3",
        "method": "POST",
        "path": "/api/chat/message",
        "status": 200,
        "duration_ms": 42.7,
        "origin_latitude": 10.7725,
        "origin_longitude": 106.6980,
        "prompt": "Find quiet coffee near my home address tonight",
    }
    return {
        "redacted_sample_log": sanitize_log_payload(
            raw_example,
            redact_pii=not settings.observability_debug_sensitive_logs,
        ),
        "privacy_policy": {
            "log_gps_coordinates": settings.observability_debug_sensitive_logs,
            "log_raw_prompts": settings.observability_debug_sensitive_logs,
        },
        "retention_policy": {
            "application_logs_days": settings.log_retention_days,
            "metrics_rollup_days": settings.metrics_retention_days,
            "audit_logs_days": settings.audit_log_retention_days,
            "trace_metadata_days": 14,
        },
    }


@router.get("/features")
def operations_features() -> dict:
    """Return M0-M5 module & experimental feature-flag status and metadata (M0-30)."""
    return {
        "environment": settings.normalized_app_env,
        "features": feature_flags_snapshot(),
        "catalog": describe_feature_flags(),
    }
