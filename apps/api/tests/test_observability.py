"""M0-28 Observability tests: structured logs, PII/GPS/prompt masking, cross-module trace_id, p95 & error rate."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.logging import (
    JsonLogFormatter,
    RequestIdLogFilter,
    redact_sensitive_text,
    sanitize_log_payload,
)
from app.core.observability import MetricsRegistry, resolve_module_for_path
from app.core.request_context import (
    current_module,
    current_request_id,
    current_trace_id,
    extract_trace_id,
)
from tests.helpers import bearer_for, make_user

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_pii_default_redaction_strips_gps_prompts_and_secrets():
    raw_msg = (
        'POST /api/chat payload={"latitude": 10.7725, "longitude": 106.6980, '
        '"prompt": "My home street is 12 Le Loi"} POINT(106.698 10.7725) '
        "Authorization: Bearer jwt.token.value?token=secret123"
    )
    redacted = redact_sensitive_text(raw_msg, redact_pii=True)
    assert "10.7725" not in redacted
    assert "106.698" not in redacted
    assert "My home street" not in redacted
    assert "jwt.token.value" not in redacted
    assert "secret123" not in redacted
    assert "[REDACTED_GPS]" in redacted
    assert "[REDACTED_PROMPT]" in redacted
    assert "[REDACTED]" in redacted

    structured = sanitize_log_payload(
        {
            "request_id": "req-1",
            "trace_id": "trace-1",
            "module": "M3",
            "duration_ms": 23.4,
            "lat": 10.7725,
            "lon": 106.698,
            "prompt": "Find nearby bars tonight",
            "token": "top-secret",
            "nested": {"user_latitude": 10.8, "user_lat": 10.8, "user_message": "private"},
        }
    )
    assert structured["duration_ms"] == 23.4
    assert structured["lat"] == "[REDACTED_GPS]"
    assert structured["lon"] == "[REDACTED_GPS]"
    assert structured["prompt"] == "[REDACTED_PROMPT]"
    assert structured["token"] == "[REDACTED]"
    assert structured["nested"]["user_lat"] == "[REDACTED_GPS]"
    assert structured["nested"]["user_message"] == "[REDACTED_PROMPT]"


def test_trace_id_resolution_and_cross_module_classification():
    assert extract_trace_id("trace-client-abc", None, "req-1") == "trace-client-abc"
    assert (
        extract_trace_id(None, "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01", "req-1")
        == "4bf92f3577b34da6a3ce929d0e0e4736"
    )
    assert extract_trace_id(None, None, "req-fallback-1") == "req-fallback-1"

    assert resolve_module_for_path("/health") == "M0"
    assert resolve_module_for_path("/api/pois") == "M1"
    assert resolve_module_for_path("/api/routing/capabilities") == "M2"
    assert resolve_module_for_path("/api/chat/status") == "M3"
    assert resolve_module_for_path("/api/models-3d/calibration") == "M4"
    assert resolve_module_for_path("/api/payments/status") == "M5"

    formatter = JsonLogFormatter(redact_pii=True)
    log_filter = RequestIdLogFilter()
    t1 = current_request_id.set("req-x")
    t2 = current_trace_id.set("trace-m0-m5-flow")
    t3 = current_module.set("M2")
    try:
        record = logging.LogRecord("urbannexa.routing", logging.INFO, __file__, 1, "lat=10.77 lon=106.70", (), None)
        assert log_filter.filter(record) is True
        parsed = json.loads(formatter.format(record))
        assert parsed["request_id"] == "req-x"
        assert parsed["trace_id"] == "trace-m0-m5-flow"
        assert parsed["module"] == "M2"
        assert "10.77" not in parsed["message"]
        assert "[REDACTED_GPS]" in parsed["message"]
    finally:
        current_module.reset(t3)
        current_trace_id.reset(t2)
        current_request_id.reset(t1)


def test_metrics_registry_percentiles_and_error_rates():
    reg = MetricsRegistry(maxlen=100)
    # 20 latency samples: 10, 20, ..., 200 ms; 17x 200 OK, 2x 404, 1x 500
    for idx in range(1, 21):
        status = 500 if idx == 20 else 404 if idx in (18, 19) else 200
        module = "M3" if idx % 2 == 0 else "M1"
        reg.record(module=module, status_code=status, duration_ms=float(idx * 10), now_ts=1_000.0)

    snap = reg.snapshot(window_seconds=60, now_ts=1_020.0)
    assert snap["requests"] == 20
    assert snap["errors_4xx"] == 2
    assert snap["errors_5xx"] == 1
    assert snap["server_error_rate"] == 0.05
    assert snap["total_error_rate"] == 0.15
    assert snap["latency_ms"]["p50"] == 105.0
    assert snap["latency_ms"]["p95"] == 190.5
    assert snap["latency_ms"]["p99"] == 198.1
    assert snap["by_module"]["M3"]["requests"] == 10
    assert snap["by_module"]["M1"]["requests"] == 10

    prom = reg.render_prometheus(window_seconds=60, now_ts=1_020.0)
    assert 'urbannexa_http_request_duration_ms{quantile="0.95"} 190.5' in prom
    assert 'urbannexa_module_p95_ms{module="M3"}' in prom


def test_cross_module_tracing_ops_metrics_and_dashboard_artifacts(client: TestClient, db_session, caplog):
    shared_trace = "4bf92f3577b34da6a3ce929d0e0e4736"
    with caplog.at_level(logging.INFO, logger="urbannexa.request"):
        for path in (
            "/health",
            "/api/pois?lat=10.7725&lon=106.6980&prompt=secret-home-query",
            "/api/routing/capabilities",
            "/api/chat/status",
            "/api/models-3d/calibration",
            "/api/payments/status",
        ):
            res = client.get(path, headers={"X-Trace-ID": shared_trace})
            assert res.status_code == 200
            assert res.headers.get("X-Trace-ID") == shared_trace
            assert res.headers.get("X-Request-ID")

    captured = "\n".join(caplog.messages)
    assert shared_trace in captured
    assert "10.7725" not in captured
    assert "secret-home-query" not in captured

    # Ops telemetry endpoints deny unauthenticated and non-ops users
    assert client.get("/api/ops/metrics").status_code == 401
    traveler = make_user(db_session, "traveler", email="obs-traveler@example.test")
    assert client.get("/api/ops/metrics", headers=bearer_for(traveler)).status_code == 403

    admin = make_user(db_session, "admin", email="obs-admin@example.test")
    headers = bearer_for(admin, amr=("pwd", "otp"))

    metrics_res = client.get("/api/ops/metrics", headers=headers)
    assert metrics_res.status_code == 200
    body = metrics_res.json()
    assert body["requests"] >= 6
    assert "p95" in body["latency_ms"]
    assert "server_error_rate" in body
    assert body["privacy_policy"] == {"log_gps_coordinates": False, "log_raw_prompts": False}
    assert body["retention_policy"]["application_logs_days"] == 30
    assert body["retention_policy"]["audit_logs_days"] == 365

    prom_res = client.get("/api/ops/metrics/prometheus", headers=headers)
    assert prom_res.status_code == 200
    assert "urbannexa_http_request_duration_ms" in prom_res.text

    sample_res = client.get("/api/ops/observability/sample", headers=headers)
    assert sample_res.status_code == 200
    sample_log = sample_res.json()["redacted_sample_log"]
    assert sample_log["origin_latitude"] == "[REDACTED_GPS]"
    assert sample_log["prompt"] == "[REDACTED_PROMPT]"

    dashboard_path = REPO_ROOT / "docs/observability/grafana-urbannexa-dashboard.json"
    dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
    assert len(dashboard["panels"]) >= 4
    exprs = [t["expr"] for panel in dashboard["panels"] for t in panel.get("targets", [])]
    assert any("urbannexa_http_request_duration_ms" in e for e in exprs)
    assert any("urbannexa_http_server_error_rate" in e for e in exprs)
