"""M2-09 & M2-10: Versioned routing cache and idempotent outbox invalidation consumer."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import AuditLog, Itinerary, ItineraryStop, POIEntrance
from app.schemas.routing import InvalidationEventRequest, InvalidationEventResponse, RouteEndpoint
from app.services.rate_limit import _redis


def departure_time_bucket(departure_at: datetime, bucket_minutes: int | None = None) -> str:
    """Bucket a timestamp in UTC to keep cache keys deterministic across timezones."""
    step = max(5, bucket_minutes if bucket_minutes is not None else settings.routing_departure_bucket_minutes)
    utc_dt = departure_at.astimezone(timezone.utc) if departure_at.tzinfo else departure_at.replace(tzinfo=timezone.utc)
    floored_min = (utc_dt.minute // step) * step
    return utc_dt.replace(minute=floored_min, second=0, microsecond=0).strftime("%Y%m%dT%H%MZ")


def endpoint_cache_token(point: RouteEndpoint, coords: tuple[float, float]) -> str:
    lat_s, lon_s = f"{coords[0]:.6f}", f"{coords[1]:.6f}"
    if point.entrance_id:
        return f"ent:{point.entrance_id}@{lat_s},{lon_s}"
    return f"pt:{lat_s},{lon_s}"


def build_route_cache_key(
    *,
    origin_token: str,
    destination_token: str,
    mode: str,
    departure_bucket: str,
    provider: str,
    network_version: str | None,
    origin_entrance_version: str = "v1",
    destination_entrance_version: str = "v1",
) -> str:
    raw = "|".join(
        [
            "m2route",
            provider,
            network_version or "unknown",
            mode,
            departure_bucket,
            origin_token,
            origin_entrance_version,
            destination_token,
            destination_entrance_version,
        ]
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"urbannexa:route:{provider}:{mode}:{digest}"


def entrance_version_for(db: Session | None, entrance_id: str | None) -> str:
    if db is None or not entrance_id:
        return "none"
    row = db.get(POIEntrance, entrance_id)
    if row is None:
        return "missing"
    stamp = row.updated_at.isoformat() if row.updated_at else "0"
    return f"{int(bool(row.active))}:{stamp}"


class RoutingCache:
    """Thread-safe versioned routing cache with optional Redis backing and LRU memory fallback."""

    def __init__(self, max_entries: int = 1024) -> None:
        self.max_entries = max(16, max_entries)
        self._lock = threading.Lock()
        self._mem: OrderedDict[str, tuple[float, dict, set[str]]] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._invalidations = 0
        self._redis_backoff_until = 0.0

    def _use_redis(self) -> bool:
        return settings.app_env.lower() != "test" and time.monotonic() >= self._redis_backoff_until

    def get(self, key: str) -> dict | None:
        now = time.monotonic()
        with self._lock:
            entry = self._mem.get(key)
            if entry is not None:
                expires_at, payload, _tags = entry
                if expires_at > now:
                    self._mem.move_to_end(key)
                    self._hits += 1
                    return dict(payload)
                self._mem.pop(key, None)

        if self._use_redis():
            try:
                raw = _redis().get(key)
                if raw:
                    data = json.loads(raw)
                    with self._lock:
                        self._hits += 1
                    return data
            except Exception:
                self._redis_backoff_until = time.monotonic() + 10.0

        with self._lock:
            self._misses += 1
        return None

    def set(self, key: str, payload: dict, *, ttl_seconds: int, tags: set[str] | None = None) -> None:
        ttl = max(1, int(ttl_seconds))
        tag_set = set(tags or ())
        with self._lock:
            self._mem[key] = (time.monotonic() + ttl, dict(payload), tag_set)
            self._mem.move_to_end(key)
            while len(self._mem) > self.max_entries:
                self._mem.popitem(last=False)

        if self._use_redis():
            try:
                _redis().setex(key, ttl, json.dumps(payload, default=str))
            except Exception:
                self._redis_backoff_until = time.monotonic() + 10.0

    def invalidate_by_tags(self, match_tags: set[str]) -> int:
        if not match_tags:
            return 0
        removed_keys: list[str] = []
        with self._lock:
            for k, (_exp, _payload, tags) in list(self._mem.items()):
                if tags & match_tags:
                    self._mem.pop(k, None)
                    removed_keys.append(k)
            self._invalidations += len(removed_keys)
        if removed_keys and self._use_redis():
            try:
                _redis().delete(*removed_keys)
            except Exception:
                self._redis_backoff_until = time.monotonic() + 10.0
        return len(removed_keys)

    def clear(self) -> int:
        with self._lock:
            count = len(self._mem)
            self._mem.clear()
            self._hits = 0
            self._misses = 0
            self._invalidations = 0
            return count

    def stats(self) -> dict:
        with self._lock:
            total = self._hits + self._misses
            return {
                "entries": len(self._mem),
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": round(self._hits / total, 4) if total else 0.0,
                "invalidations": self._invalidations,
            }


routing_cache = RoutingCache()


def ttl_for_provider(provider_id: str) -> int:
    if provider_id == "valhalla_pedestrian":
        return settings.routing_walking_cache_ttl_seconds
    if provider_id == "goong_directions_v2":
        return settings.goong_eta_ttl_seconds
    return settings.routing_cache_ttl_seconds


def process_invalidation_event(db: Session, event: InvalidationEventRequest) -> InvalidationEventResponse:
    """Idempotent consumer for PoiPublished, EntranceChanged, and GraphVersionUpdated."""
    existing = db.scalar(
        select(AuditLog.id).where(AuditLog.action == "routing.invalidated", AuditLog.target_id == event.event_id)
    )
    if existing is not None:
        return InvalidationEventResponse(
            event_id=event.event_id,
            event_type=event.event_type,
            duplicate_ignored=True,
            cache_entries_invalidated=0,
            affected_itinerary_ids=[],
            stale_flagged=False,
        )

    tags: set[str] = set()
    if event.poi_id:
        tags.add(f"poi:{event.poi_id}")
    if event.entrance_id:
        tags.add(f"ent:{event.entrance_id}")
    if event.old_network_version:
        tags.add(f"net:{event.old_network_version}")

    invalidated = routing_cache.invalidate_by_tags(tags)

    affected_ids: set[str] = set()
    if event.event_type == "GraphVersionUpdated" and event.old_network_version:
        itins = db.scalars(select(Itinerary)).all()
        for itin in itins:
            constraints = dict(itin.constraints or {})
            snapshot = constraints.get("route_snapshot") or []
            if any(
                isinstance(leg, dict) and leg.get("network_version") == event.old_network_version
                for leg in snapshot
            ):
                affected_ids.add(itin.id)
    elif event.entrance_id or event.poi_id:
        query = select(ItineraryStop.itinerary_id)
        if event.entrance_id and event.poi_id:
            query = query.where((ItineraryStop.entrance_id == event.entrance_id) | (ItineraryStop.poi_id == event.poi_id))
        elif event.entrance_id:
            query = query.where(ItineraryStop.entrance_id == event.entrance_id)
        else:
            query = query.where(ItineraryStop.poi_id == event.poi_id)
        affected_ids.update(db.scalars(query).all())

    now_iso = datetime.now(timezone.utc).isoformat()
    stale_flagged = False
    for itin_id in sorted(affected_ids):
        itin = db.get(Itinerary, itin_id)
        if itin is None:
            continue
        constraints = dict(itin.constraints or {})
        constraints["routing_stale"] = True
        constraints["routing_stale_reason"] = event.event_type
        constraints["routing_stale_at"] = now_iso
        seen_events = list(constraints.get("routing_stale_event_ids") or [])
        if event.event_id not in seen_events:
            seen_events.append(event.event_id)
        constraints["routing_stale_event_ids"] = seen_events[-20:]
        if event.new_network_version:
            constraints["routing_expected_network_version"] = event.new_network_version
        itin.constraints = constraints
        stale_flagged = True

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=None,
            action="routing.invalidated",
            target_type="routing_event",
            target_id=event.event_id,
            details={
                "event_type": event.event_type,
                "poi_id": event.poi_id,
                "entrance_id": event.entrance_id,
                "old_network_version": event.old_network_version,
                "new_network_version": event.new_network_version,
                "cache_entries_invalidated": invalidated,
                "affected_itineraries": len(affected_ids),
            },
        )
    )
    db.commit()

    return InvalidationEventResponse(
        event_id=event.event_id,
        event_type=event.event_type,
        duplicate_ignored=False,
        cache_entries_invalidated=invalidated,
        affected_itinerary_ids=sorted(affected_ids),
        stale_flagged=stale_flagged,
    )


def clear_itinerary_stale_flag(db: Session, itinerary_id: str) -> bool:
    """Called after M5 recomputes legs to acknowledge routing freshness."""
    itin = db.get(Itinerary, itinerary_id)
    if itin is None:
        return False
    constraints = dict(itin.constraints or {})
    if not constraints.get("routing_stale"):
        return False
    constraints["routing_stale"] = False
    constraints["routing_recomputed_at"] = datetime.now(timezone.utc).isoformat()
    itin.constraints = constraints
    db.commit()
    return True


def is_itinerary_routing_stale(db: Session, itinerary_id: str) -> tuple[bool, str | None]:
    itin = db.get(Itinerary, itinerary_id)
    if itin is None:
        return False, None
    constraints = itin.constraints if isinstance(itin.constraints, dict) else {}
    return bool(constraints.get("routing_stale")), constraints.get("routing_stale_reason")
