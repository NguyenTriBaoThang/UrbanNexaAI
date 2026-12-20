"""M2-08 & M2-24: Directed asymmetric routing matrix with batching, cache, and bounded concurrency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event

from sqlalchemy.orm import Session

from app.adapters.routing.provider import NoRouteFound, RoutingProviderError
from app.core.config import settings
from app.schemas.routing import (
    MatrixCell,
    MatrixEndpoint,
    MatrixRequest,
    MatrixResult,
    RouteEndpoint,
    RouteRequest,
)
from app.services.routing_service import resolve_route, walking_provider


def _to_route_endpoint(pt: MatrixEndpoint) -> RouteEndpoint:
    return RouteEndpoint(
        id=pt.id,
        entrance_id=pt.entrance_id,
        latitude=pt.latitude,
        longitude=pt.longitude,
    )


def _same_endpoint(a: MatrixEndpoint, b: MatrixEndpoint) -> bool:
    if a.entrance_id and b.entrance_id and a.entrance_id == b.entrance_id:
        return True
    if a.latitude is not None and b.latitude is not None and a.longitude is not None and b.longitude is not None:
        return round(a.latitude, 6) == round(b.latitude, 6) and round(a.longitude, 6) == round(b.longitude, 6)
    return False


def compute_directed_matrix(
    request: MatrixRequest,
    db: Session,
    *,
    cancel_event: Event | None = None,
    max_concurrency: int | None = None,
) -> MatrixResult:
    """Compute an asymmetric origin x destination matrix preserving exact input axis ID order."""
    pair_count = len(request.origins) * len(request.destinations)
    if pair_count > settings.routing_max_matrix_size:
        raise ValueError(
            f"Matrix size {pair_count} exceeds configured limit {settings.routing_max_matrix_size}."
        )

    # Fast path: Valhalla native /sources_to_targets for coordinate-only walking matrices
    if (
        request.mode == "walking"
        and all(p.latitude is not None and p.longitude is not None and p.entrance_id is None for p in request.origins)
        and all(
            p.latitude is not None and p.longitude is not None and p.entrance_id is None for p in request.destinations
        )
    ):
        walker = walking_provider()
        if walker is not None:
            try:
                version, rows = walker.get_matrix(
                    [(p.latitude, p.longitude) for p in request.origins],  # type: ignore[misc]
                    [(p.latitude, p.longitude) for p in request.destinations],  # type: ignore[misc]
                    mode="walking",
                )
                if request.network_version and request.network_version != version:
                    return MatrixResult(
                        mode=request.mode,
                        departure_at=request.departure_at,
                        network_version=None,
                        cells=[
                            MatrixCell(
                                origin_id=o.id,
                                destination_id=d.id,
                                status="unavailable",
                                distance_m=None,
                                duration_sec=None,
                            )
                            for o in request.origins
                            for d in request.destinations
                        ],
                    )
                cells: list[MatrixCell] = []
                for oi, origin in enumerate(request.origins):
                    for di, dest in enumerate(request.destinations):
                        if _same_endpoint(origin, dest):
                            cells.append(
                                MatrixCell(
                                    origin_id=origin.id,
                                    destination_id=dest.id,
                                    status="ok",
                                    distance_m=0,
                                    duration_sec=0,
                                )
                            )
                            continue
                        dist_m, dur_s, status = rows[oi][di]
                        cells.append(
                            MatrixCell(
                                origin_id=origin.id,
                                destination_id=dest.id,
                                status=status,  # type: ignore[arg-type]
                                distance_m=dist_m,
                                duration_sec=dur_s,
                            )
                        )
                return MatrixResult(
                    mode=request.mode,
                    departure_at=request.departure_at,
                    network_version=version,
                    cells=cells,
                )
            except NoRouteFound:
                pass
            except RoutingProviderError:
                # Fall through to per-pair resolution (which respects circuit breaker, cache, and per-cell errors)
                pass

    # Never share a caller's SQLAlchemy Session across threads (SQLite StaticPool and
    # PostgreSQL Session state are not thread-safe). Native batch providers (Valhalla
    # /sources_to_targets) handle parallel matrix evaluation on the server side; for
    # coordinate-only calls without a DB session, fan out up to routing_max_concurrency.
    workers = 1 if db is not None else max(1, min(max_concurrency or settings.routing_max_concurrency, pair_count))

    ordered_pairs: list[tuple[MatrixEndpoint, MatrixEndpoint]] = [
        (origin, dest) for origin in request.origins for dest in request.destinations
    ]
    resolved_cells: dict[tuple[str, str], MatrixCell] = {}
    network_versions: set[str] = set()

    def _solve_pair(origin: MatrixEndpoint, dest: MatrixEndpoint) -> tuple[MatrixCell, str | None]:
        if cancel_event is not None and cancel_event.is_set():
            return (
                MatrixCell(
                    origin_id=origin.id,
                    destination_id=dest.id,
                    status="unavailable",
                    distance_m=None,
                    duration_sec=None,
                ),
                None,
            )
        if _same_endpoint(origin, dest):
            return (
                MatrixCell(
                    origin_id=origin.id,
                    destination_id=dest.id,
                    status="ok",
                    distance_m=0,
                    duration_sec=0,
                ),
                request.network_version,
            )
        sub_req = RouteRequest(
            origin=_to_route_endpoint(origin),
            destination=_to_route_endpoint(dest),
            mode=request.mode,
            departure_at=request.departure_at,
            network_version=request.network_version,
        )
        res = resolve_route(sub_req, db)
        cell = MatrixCell(
            origin_id=origin.id,
            destination_id=dest.id,
            status=res.status,
            distance_m=res.distance_m,
            duration_sec=res.duration_sec,
        )
        return cell, res.network_version

    if workers == 1:
        for origin, dest in ordered_pairs:
            cell, ver = _solve_pair(origin, dest)
            resolved_cells[(origin.id, dest.id)] = cell
            if ver:
                network_versions.add(ver)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(_solve_pair, origin, dest): (origin.id, dest.id)
                for origin, dest in ordered_pairs
            }
            for future in as_completed(futures):
                key = futures[future]
                try:
                    cell, ver = future.result()
                except Exception:
                    cell, ver = (
                        MatrixCell(
                            origin_id=key[0],
                            destination_id=key[1],
                            status="unavailable",
                            distance_m=None,
                            duration_sec=None,
                        ),
                        None,
                    )
                resolved_cells[key] = cell
                if ver:
                    network_versions.add(ver)

    actual_version = next(iter(network_versions)) if len(network_versions) == 1 else None
    ordered_output = [resolved_cells[(o.id, d.id)] for o, d in ordered_pairs]
    return MatrixResult(
        mode=request.mode,
        departure_at=request.departure_at,
        network_version=actual_version,
        cells=ordered_output,
    )
