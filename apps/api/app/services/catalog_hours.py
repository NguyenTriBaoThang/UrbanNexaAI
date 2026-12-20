"""M1-03: Multi-window Vietnamese opening-hours parser and evaluator (Asia/Ho_Chi_Minh).

Handles multiple time windows per day (e.g. lunch break closures), overnight cross-midnight
windows (e.g. 18:00-02:00), Vietnamese public holidays / special-date overrides, temporary
closures, and strictly distinguishes missing/unverified hours ('unknown') from 'closed'.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HCMC_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

DAY_KEYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
OSM_DAY_MAP: dict[str, int] = {
    "mo": 0,
    "mon": 0,
    "t2": 0,
    "tu": 1,
    "tue": 1,
    "t3": 1,
    "we": 2,
    "wed": 2,
    "t4": 2,
    "th": 3,
    "thu": 3,
    "t5": 3,
    "fr": 4,
    "fri": 4,
    "t6": 4,
    "sa": 5,
    "sat": 5,
    "t7": 5,
    "su": 6,
    "sun": 6,
    "cn": 6,
}

VN_RECURRING_HOLIDAYS: set[str] = {
    "01-01",  # New Year
    "04-30",  # Reunification Day
    "05-01",  # International Workers' Day
    "09-02",  # Vietnam National Day
}

_TIME_RANGE_RE = re.compile(r"(\d{1,2}):(\d{2})\s*[-–—]\s*(\d{1,2}):(\d{2})")


@dataclass(frozen=True, slots=True)
class HoursEvaluation:
    state: str  # 'open' | 'closed' | 'temporarily_closed' | 'unknown'
    is_open: bool | None
    missing_hours: bool
    reason: str
    active_window: str | None = None
    evaluated_local: str | None = None


def _parse_hhmm(hhmm: str) -> int | None:
    parts = hhmm.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if hour == 24 and minute == 0:
        return 24 * 60
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def parse_opening_hours_text(raw_text: str | None) -> dict:
    """Convert common OSM / VN human opening_hours text into canonical structured_hours.

    Returns an empty dict when raw_text is empty or unparseable so callers keep 'unknown'
    instead of fabricating hours.
    """
    if not raw_text or not raw_text.strip():
        return {}
    cleaned = raw_text.strip()
    lower = cleaned.casefold()
    if lower in {"24/7", "24h", "cả ngày", "mở cửa cả ngày"}:
        return {
            "timezone": "Asia/Ho_Chi_Minh",
            "days": {d: [{"open": "00:00", "close": "24:00"}] for d in DAY_KEYS},
        }
    if lower in {"closed", "đóng cửa", "tạm đóng cửa", "temporarily closed"}:
        return {
            "timezone": "Asia/Ho_Chi_Minh",
            "temporarily_closed": "tạm" in lower or "temporar" in lower,
            "days": {d: [] for d in DAY_KEYS},
        }

    days: dict[str, list[dict[str, str]]] = {}
    clauses = [c.strip() for c in re.split(r"[;|]", cleaned) if c.strip()]
    matched_any = False

    for clause in clauses:
        ranges = _TIME_RANGE_RE.findall(clause)
        if not ranges:
            if re.search(r"\boff\b|\bclosed\b|nghỉ|đóng", clause, flags=re.IGNORECASE):
                target_days = _extract_day_indices(clause)
                if target_days:
                    matched_any = True
                    for idx in target_days:
                        days[DAY_KEYS[idx]] = []
            continue

        windows: list[dict[str, str]] = []
        for h1, m1, h2, m2 in ranges:
            o_str = f"{int(h1):02d}:{int(m1):02d}"
            c_str = f"{int(h2):02d}:{int(m2):02d}"
            if _parse_hhmm(o_str) is not None and _parse_hhmm(c_str) is not None:
                windows.append({"open": o_str, "close": c_str})
        if not windows:
            continue

        matched_any = True
        prefix = _TIME_RANGE_RE.split(clause)[0].strip()
        target_days = _extract_day_indices(prefix) if prefix else list(range(7))
        if not target_days:
            target_days = list(range(7))
        for idx in target_days:
            days[DAY_KEYS[idx]] = list(windows)

    if not matched_any:
        return {}
    for d in DAY_KEYS:
        days.setdefault(d, [])
    return {"timezone": "Asia/Ho_Chi_Minh", "days": days}


def _extract_day_indices(prefix: str) -> list[int]:
    if not prefix:
        return []
    tokens = re.findall(r"[A-Za-zÀ-ỹ0-9]+(?:\s*-\s*[A-Za-zÀ-ỹ0-9]+)?", prefix.casefold())
    indices: list[int] = []
    for tok in tokens:
        if "-" in tok:
            left, right = [p.strip() for p in tok.split("-", 1)]
            i1 = OSM_DAY_MAP.get(left[:3], OSM_DAY_MAP.get(left))
            i2 = OSM_DAY_MAP.get(right[:3], OSM_DAY_MAP.get(right))
            if i1 is not None and i2 is not None:
                if i1 <= i2:
                    indices.extend(range(i1, i2 + 1))
                else:
                    indices.extend(list(range(i1, 7)) + list(range(0, i2 + 1)))
        else:
            idx = OSM_DAY_MAP.get(tok[:3], OSM_DAY_MAP.get(tok))
            if idx is not None:
                indices.append(idx)
    return sorted(set(indices))


def has_known_hours(structured_hours: dict | None, raw_opening_hours: str | None = None) -> bool:
    if isinstance(structured_hours, dict) and (
        structured_hours.get("temporarily_closed")
        or bool(structured_hours.get("days"))
        or bool(structured_hours.get("holiday_overrides"))
    ):
        return True
    parsed = parse_opening_hours_text(raw_opening_hours)
    return bool(parsed)


def evaluate_poi_hours(
    structured_hours: dict | None,
    raw_opening_hours: str | None,
    when: datetime | None,
) -> HoursEvaluation:
    """Evaluate POI operating state at `when` in Asia/Ho_Chi_Minh timezone."""
    schedule = structured_hours if isinstance(structured_hours, dict) and structured_hours else {}
    if not schedule and raw_opening_hours:
        schedule = parse_opening_hours_text(raw_opening_hours)

    if not schedule:
        return HoursEvaluation(
            state="unknown",
            is_open=None,
            missing_hours=True,
            reason="missing_hours",
        )

    if schedule.get("temporarily_closed"):
        return HoursEvaluation(
            state="temporarily_closed",
            is_open=False,
            missing_hours=False,
            reason=str(schedule.get("closure_reason") or "temporarily_closed"),
        )

    if when is None:
        return HoursEvaluation(
            state="open" if any(schedule.get("days", {}).values()) else "closed",
            is_open=None,
            missing_hours=False,
            reason="schedule_present_no_target_timestamp",
        )

    tz_name = str(schedule.get("timezone") or "Asia/Ho_Chi_Minh")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = HCMC_TZ

    local_dt = when.astimezone(tz) if when.tzinfo else when.replace(tzinfo=tz)
    local_iso = local_dt.isoformat()
    minute_of_day = local_dt.hour * 60 + local_dt.minute

    # 1. Check active overnight window spilling over from yesterday (e.g. 22:00-02:00)
    prev_dt = local_dt - timedelta(days=1)
    prev_windows = _windows_for_date(schedule, prev_dt)
    if prev_windows is not None:
        for win in prev_windows:
            o_min = _parse_hhmm(str(win.get("open", "")))
            c_min = _parse_hhmm(str(win.get("close", "")))
            if o_min is None or c_min is None:
                continue
            if c_min < o_min and minute_of_day < c_min:
                return HoursEvaluation(
                    state="open",
                    is_open=True,
                    missing_hours=False,
                    reason="overnight_window_from_previous_day",
                    active_window=f"{win['open']}-{win['close']}",
                    evaluated_local=local_iso,
                )

    # 2. Check today's windows (including holiday overrides)
    today_windows = _windows_for_date(schedule, local_dt)
    if today_windows is None:
        return HoursEvaluation(
            state="unknown",
            is_open=None,
            missing_hours=True,
            reason="missing_day_schedule",
            evaluated_local=local_iso,
        )

    date_key = local_dt.strftime("%Y-%m-%d")
    mmdd_key = local_dt.strftime("%m-%d")
    overrides = schedule.get("holiday_overrides") or {}
    is_holiday_override = date_key in overrides or mmdd_key in overrides or (
        schedule.get("closed_on_vn_holidays") and mmdd_key in VN_RECURRING_HOLIDAYS
    )

    for win in today_windows:
        o_min = _parse_hhmm(str(win.get("open", "")))
        c_min = _parse_hhmm(str(win.get("close", "")))
        if o_min is None or c_min is None:
            continue
        if o_min == 0 and c_min == 24 * 60:
            return HoursEvaluation(
                state="open",
                is_open=True,
                missing_hours=False,
                reason="open_24h",
                active_window="00:00-24:00",
                evaluated_local=local_iso,
            )
        if c_min > o_min:
            if o_min <= minute_of_day < c_min:
                return HoursEvaluation(
                    state="open",
                    is_open=True,
                    missing_hours=False,
                    reason="holiday_window_open" if is_holiday_override else "within_daily_window",
                    active_window=f"{win['open']}-{win['close']}",
                    evaluated_local=local_iso,
                )
        elif c_min < o_min:
            # Overnight window starting today (e.g. 18:00-02:00 evaluated at 23:15)
            if minute_of_day >= o_min:
                return HoursEvaluation(
                    state="open",
                    is_open=True,
                    missing_hours=False,
                    reason="overnight_window_open",
                    active_window=f"{win['open']}-{win['close']}",
                    evaluated_local=local_iso,
                )

    return HoursEvaluation(
        state="closed",
        is_open=False,
        missing_hours=False,
        reason="holiday_closed" if is_holiday_override else "outside_operating_windows",
        evaluated_local=local_iso,
    )


def _windows_for_date(schedule: dict, local_dt: datetime) -> list[dict] | None:
    overrides = schedule.get("holiday_overrides")
    date_key = local_dt.strftime("%Y-%m-%d")
    mmdd_key = local_dt.strftime("%m-%d")
    if isinstance(overrides, dict):
        if date_key in overrides:
            return list(overrides[date_key] or [])
        if mmdd_key in overrides:
            return list(overrides[mmdd_key] or [])
    if schedule.get("closed_on_vn_holidays") and mmdd_key in VN_RECURRING_HOLIDAYS:
        return []
    days = schedule.get("days")
    if not isinstance(days, dict) or not days:
        return None
    day_key = DAY_KEYS[local_dt.weekday()]
    if day_key not in days:
        return []
    return list(days.get(day_key) or [])
