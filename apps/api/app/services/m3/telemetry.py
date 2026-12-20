"""M3-30: PII-safe latency, token/cost, fallback-rate, and tool-error telemetry collector."""

from __future__ import annotations

import math
import re
import statistics
import threading
from collections import Counter, deque
from dataclasses import dataclass, field


_PII_PATTERNS = (
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"\b(?:\+84|0)(?:\d[\s.-]?){8,10}\b"),
    re.compile(r"(?:sk-|AIza)[A-Za-z0-9_\-]{12,}"),
)


def redact_pii(text: str) -> str:
    cleaned = text
    for pat in _PII_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


@dataclass
class M3TelemetryCollector:
    latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=2000))
    total_requests: int = 0
    fallback_count: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    prompt_tokens_est: int = 0
    completion_tokens_est: int = 0
    security_blocks: int = 0
    grounding_warnings: int = 0
    by_mode: Counter[str] = field(default_factory=Counter)
    by_intent: Counter[str] = field(default_factory=Counter)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record(
        self,
        *,
        latency_ms: float,
        assistant_mode: str,
        primary_intent: str,
        tools_invoked: int,
        tool_error: bool = False,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        security_flagged: bool = False,
        grounding_failed: bool = False,
    ) -> None:
        with self._lock:
            self.total_requests += 1
            self.latencies_ms.append(round(latency_ms, 2))
            if assistant_mode in {"local_fallback", "mock_offline"}:
                self.fallback_count += 1
            self.tool_calls += tools_invoked
            if tool_error:
                self.tool_errors += 1
            self.prompt_tokens_est += prompt_tokens
            self.completion_tokens_est += completion_tokens
            if security_flagged:
                self.security_blocks += 1
            if grounding_failed:
                self.grounding_warnings += 1
            self.by_mode[assistant_mode] += 1
            self.by_intent[primary_intent] += 1

    def snapshot(self) -> dict:
        with self._lock:
            lat_copy = list(self.latencies_ms)
            total_req = self.total_requests
            fb_count = self.fallback_count
            t_calls = self.tool_calls
            t_errs = self.tool_errors
            sec_blocks = self.security_blocks
            g_warns = self.grounding_warnings
            p_tok = self.prompt_tokens_est
            c_tok = self.completion_tokens_est
            by_mode = dict(self.by_mode)
            by_intent = dict(self.by_intent)
        if lat_copy:
            s = sorted(lat_copy)
            p50 = round(statistics.median(s), 2)
            p95 = round(s[min(len(s) - 1, int(math.ceil(0.95 * len(s))) - 1)], 2)
        else:
            p50 = 0.0
            p95 = 0.0
        est_cost_usd = round((p_tok * 0.15 + c_tok * 0.60) / 1_000_000.0, 6)
        return {
            "total_requests": total_req,
            "p50_latency_ms": p50,
            "p95_latency_ms": p95,
            "fallback_rate": round(fb_count / max(1, total_req), 4),
            "tool_calls_total": t_calls,
            "tool_error_rate": round(t_errs / max(1, t_calls), 4),
            "security_blocks": sec_blocks,
            "grounding_warnings": g_warns,
            "prompt_tokens_est": p_tok,
            "completion_tokens_est": c_tok,
            "estimated_cost_usd": est_cost_usd,
            "by_mode": by_mode,
            "by_intent": by_intent,
            "pii_logging_enabled": False,
        }

    def reset(self) -> None:
        with self._lock:
            self.latencies_ms.clear()
            self.total_requests = 0
            self.fallback_count = 0
            self.tool_calls = 0
            self.tool_errors = 0
            self.prompt_tokens_est = 0
            self.completion_tokens_est = 0
            self.security_blocks = 0
            self.grounding_warnings = 0
            self.by_mode.clear()
            self.by_intent.clear()


m3_telemetry = M3TelemetryCollector()
