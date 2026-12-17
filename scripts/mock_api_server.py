"""Lightweight UrbanNexaAI contract mock server for M0-M5 parallel development.

Serves contract fixtures from docs/contracts/fixtures/m0_contracts.json and docs/openapi.json
covering catalog POIs/entrances, route matrix/road, itinerary preview/plan, AI chat,
3D GeoViz registry, and idempotent booking holds with X-Request-ID propagation.
"""

from __future__ import annotations

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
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


def dispatch_mock_request(
    method: str,
    path: str,
    body: dict | None = None,
    idempotency_key: str | None = None,
) -> tuple[int, dict | list]:
    fixtures = load_fixtures()
    parsed_url = urlsplit(path)
    clean_path = parsed_url.path
    query = parse_qs(parsed_url.query)

    if method == "POST" and idempotency_key:
        cache_key = f"{method}:{clean_path}:{idempotency_key}"
        if cache_key in _IDEMPOTENCY_STORE:
            return _IDEMPOTENCY_STORE[cache_key]

    if method == "GET" and clean_path == "/":
        return 200, {"name": "UrbanNexaAI Mock Contract API", "docs": "/docs", "openapi": "/openapi.json"}
    if method == "GET" and clean_path == "/health":
        return 200, {"status": "ok"}
    if method == "GET" and clean_path == "/ready":
        return 200, {"status": "ready", "database": "mock", "redis": "mock", "timezone": "Asia/Ho_Chi_Minh"}
    if method == "GET" and clean_path == "/openapi.json" and OPENAPI_PATH.is_file():
        return 200, json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))

    # M1 Catalog mock endpoints
    pilot_pois = fixtures.get("pilot_catalog_pois") or [fixtures["m1_poi_slot"]]
    if method == "GET" and clean_path == "/api/pois":
        category = (query.get("category") or [""])[0].strip().lower()
        items = [p for p in pilot_pois if not category or p.get("category", "").lower() == category]
        return 200, items

    if method == "GET" and clean_path.startswith("/api/pois/") and clean_path.endswith("/entrances"):
        poi_id = clean_path.split("/")[3]
        entrances = [e for e in fixtures.get("pilot_entrances", []) if e.get("poi_id") == poi_id]
        return 200, entrances

    if method == "GET" and clean_path.startswith("/api/pois/"):
        poi_id = clean_path.split("/")[3]
        match = next((p for p in pilot_pois if p.get("id") == poi_id or p.get("poi_id") == poi_id), None)
        if match:
            return 200, match
        return 404, {"error": {"code": "HTTP_ERROR", "message": f"Mock POI not found: {poi_id}", "details": []}}

    if method == "GET" and clean_path == "/api/experiences":
        m1 = fixtures["m1_poi_slot"]
        return 200, [
            {
                "id": m1["experience_id"],
                "poi_id": m1["poi_id"],
                "title": m1["name"],
                "verification_status": m1["verification_status"],
            }
        ]

    # M2 Routing & Matrix mock endpoints
    if method == "GET" and clean_path == "/api/routing/capabilities":
        return 200, {
            "provider": "mock",
            "modes": ["walking", "motorcycle", "driving", "transit"],
            "network_version": fixtures["m2_matrix_result"]["network_version"],
        }
    if method == "POST" and clean_path == "/api/routing/route":
        return 200, {
            **(body or {}), "source": "mock", "network_version": None, "status": "unavailable",
            "reason_code": "MOCK_NO_ROAD", "geometry": None, "distance_m": None, "duration_sec": None,
            "duration_precision": None, "departure_applied": False, "is_realtime": False,
        }
    if method == "POST" and clean_path == "/api/routing/matrix" and body and "mode" in body:
        # Only the first walking leg is shared by the M0 Python and TypeScript samples.
        sample = fixtures["m2_matrix_result"]
        known = sample["cells"][0]
        axes = (body.get("origins"), body.get("destinations"))
        if not body.get("departure_at") or any(
            not isinstance(axis, list) or not axis or any(not isinstance(p, dict) or not p.get("id") for p in axis)
            for axis in axes
        ):
            return 422, {"detail": "Provide departure_at and identified origins and destinations"}
        matches = (
            body["mode"] == sample["travel_mode"] and body.get("departure_at") == sample["departure_at"]
            and body.get("network_version") in (None, sample["network_version"])
        )
        cells = []
        for origin in body["origins"]:
            for destination in body["destinations"]:
                pair = {"origin_id": origin["id"], "destination_id": destination["id"]}
                if matches and all(known[k] == value for k, value in pair.items()):
                    cells.append({**pair, "status": "ok", "distance_m": known["distance_m"],
                                  "duration_sec": known["duration_s"]})
                else:
                    cells.append({**pair, "status": "unavailable", "distance_m": None, "duration_sec": None})
        return 200, {
            "mode": body["mode"], "departure_at": body["departure_at"],
            "network_version": sample["network_version"] if matches else None,
            "cells": cells,
        }
    if method == "POST" and clean_path in {"/api/routing/matrix", "/api/routing/road"}:
        return 200, fixtures["m2_matrix_result"]

    # M3 Chat & Structured Trip mock endpoints
    if method == "GET" and clean_path == "/api/chat/status":
        return 200, {"assistant_mode": "mock_offline", "llm_configured": False, "fallback_enabled": True}
    if method == "POST" and clean_path == "/api/chat/message":
        reply = dict(fixtures["m3_chat_mock_reply"])
        if isinstance(body, dict) and body.get("message"):
            reply["echo_prompt"] = body["message"]
        return 200, reply
    if method == "POST" and clean_path == "/api/trips/structured":
        return 200, {"status": "ok", "request": fixtures["m3_structured_trip_request"]}

    # M4 3D GeoViz mock endpoints
    if method == "GET" and clean_path == "/api/models-3d/calibration":
        m4 = fixtures["m4_geoviz_registry"]
        return 200, {m4["model_id"]: m4}
    if method == "GET" and clean_path == "/api/journey/pilot":
        return 200, {
            "pilot_wards": fixtures.get("pilot_wards", []),
            "ready_experiences": len(fixtures.get("pilot_catalog_pois", [])),
            "featured_model_id": fixtures["m4_geoviz_registry"]["model_id"],
        }

    # M5 Planner & Booking mock endpoints
    if method == "POST" and clean_path in {"/api/itineraries/preview", "/api/itineraries/plan"}:
        return 200, fixtures["m5_plan_preview"]
    if method == "GET" and clean_path.startswith("/api/itineraries/"):
        return 200, fixtures["m5_plan_preview"]
    if method == "GET" and clean_path == "/api/payments/status":
        return 200, {
            "provider": "vnpay",
            "environment": "sandbox",
            "payment_live_approved": False,
            "checkout_enabled": False,
        }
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
        trace_id = resolve_request_id(self.headers.get("X-Trace-ID") or req_id)
        idemp = self.headers.get("Idempotency-Key")
        body = None
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > 0:
            raw = self.rfile.read(length).decode("utf-8", "replace")
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                self._send(
                    400,
                    {
                        "error": {
                            "code": "INVALID_JSON",
                            "message": "Invalid JSON body.",
                            "details": [],
                            "request_id": req_id,
                        }
                    },
                    req_id,
                    trace_id,
                )
                return

        status, payload = dispatch_mock_request(method, self.path, body=body, idempotency_key=idemp)
        if isinstance(payload, dict) and "error" in payload:
            payload = {"error": {**payload["error"], "request_id": req_id}}
        self._send(status, payload, req_id, trace_id)

    def _send(self, status: int, payload: dict | list, req_id: str, trace_id: str) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Request-ID", req_id)
        self.send_header("X-Trace-ID", trace_id)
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
