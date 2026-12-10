"""Lightweight UrbanNexaAI contract mock server for M0-M5 parallel development.

Serves contract fixtures from docs/contracts/fixtures/m0_contracts.json and docs/openapi.json
with standard X-Request-ID propagation, error envelopes, and Idempotency-Key handling.
"""

from __future__ import annotations

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
FIXTURES_PATH = ROOT / "docs" / "contracts" / "fixtures" / "m0_contracts.json"
OPENAPI_PATH = ROOT / "docs" / "openapi.json"
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,96}$")

_IDEMPOTENCY_STORE: dict[str, tuple[int, dict]] = {}


def load_fixtures() -> dict:
    return json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))


def resolve_request_id(supplied: str | None) -> str:
    if supplied and REQUEST_ID_RE.fullmatch(supplied):
        return supplied
    return str(uuid4())


def dispatch_mock_request(method: str, path: str, body: dict | None = None, idempotency_key: str | None = None) -> tuple[int, dict]:
    fixtures = load_fixtures()
    clean_path = path.split("?", 1)[0]

    if method == "POST" and idempotency_key:
        cache_key = f"{method}:{clean_path}:{idempotency_key}"
        if cache_key in _IDEMPOTENCY_STORE:
            return _IDEMPOTENCY_STORE[cache_key]

    if method == "GET" and clean_path == "/":
        return 200, {"name": "UrbanNexaAI Mock Contract API", "docs": "/docs", "openapi": "/openapi.json"}
    if method == "GET" and clean_path == "/health":
        return 200, {"status": "ok"}
    if method == "GET" and clean_path == "/ready":
        return 200, {"status": "ready", "database": "mock", "redis": "mock"}
    if method == "GET" and clean_path == "/openapi.json" and OPENAPI_PATH.is_file():
        return 200, json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))

    # Legacy compatibility + M1-M5 mock contract endpoints
    if method == "GET" and clean_path == "/api/pois":
        return 200, [fixtures["m1_poi_slot"]]
    if method == "GET" and clean_path == "/api/models-3d/calibration":
        m4 = fixtures["m4_geoviz_registry"]
        return 200, {m4["model_id"]: m4}
    if method == "POST" and clean_path == "/api/routing/matrix":
        return 200, fixtures["m2_matrix_result"]
    if method == "POST" and clean_path == "/api/itineraries/preview":
        return 200, fixtures["m5_plan_preview"]
    if method == "POST" and clean_path == "/api/trips/structured":
        return 200, {"status": "ok", "request": fixtures["m3_structured_trip_request"]}
    if method == "POST" and clean_path == "/api/bookings":
        resp = (201, {"id": "bk-mock-001", "status": "awaiting_payment", "hold_minutes": 15, "input": body or {}})
        if idempotency_key:
            _IDEMPOTENCY_STORE[f"{method}:{clean_path}:{idempotency_key}"] = resp
        return resp

    return 404, {
        "error": {
            "code": "HTTP_ERROR",
            "message": f"Mock route not found: {method} {clean_path}",
            "details": [],
        }
    }


class MockContractHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _handle(self, method: str) -> None:
        req_id = resolve_request_id(self.headers.get("X-Request-ID"))
        idemp = self.headers.get("Idempotency-Key")
        body = None
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > 0:
            raw = self.rfile.read(length).decode("utf-8", "replace")
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                self._send(400, {"error": {"code": "INVALID_JSON", "message": "Invalid JSON body.", "details": [], "request_id": req_id}}, req_id)
                return

        status, payload = dispatch_mock_request(method, self.path, body=body, idempotency_key=idemp)
        if isinstance(payload, dict) and "error" in payload:
            payload = {"error": {**payload["error"], "request_id": req_id}}
        self._send(status, payload, req_id)

    def _send(self, status: int, payload: dict | list, req_id: str) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Request-ID", req_id)
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run UrbanNexaAI M0 contract mock server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), MockContractHandler)
    print(f"UrbanNexaAI contract mock server listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
