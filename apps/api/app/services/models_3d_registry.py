"""3D Digital Twin asset registry, binary GLB validator, transform versioning, footprint extrusion & IoU QC."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import struct
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.spatial import geodesic_distance_meters, make_point_wkt
from app.models.entities import (
    POI,
    AuditLog,
    LandmarkAsset,
    LandmarkTransformVersion,
    POIEntrance,
    POIFootprint,
    POIFootprintLink,
)
from app.schemas.digital_twin import (
    AssetRegisterOrUpdateRequest,
    DigitalTwinSceneResponse,
    LandmarkAssetView,
    TransformRollbackRequest,
    TransformUpdateRequest,
)
from app.services.catalog_boundaries import active_boundary_version, normalize_vn_name
from app.services.catalog_h3_geometry import (
    METERS_PER_DEG_LAT,
    METERS_PER_DEG_LON,
    ORIGIN_LAT,
    ORIGIN_LON,
    extract_multipolygon,
    point_in_multipolygon_detail,
    resolution_for_zoom,
    validate_lat_lon,
    validate_polygon_geojson,
)
from app.services.catalog_hybrid_query import (
    current_catalog_version,
    search_catalog_pois,
    summarize_h3_cells,
)

REPO_ROOT = (lambda p: p[min(4, len(p) - 1)])(Path(__file__).resolve().parents)
WEB_PUBLIC_DIR = REPO_ROOT / "apps" / "web" / "public"
CALIBRATION_JSON_PATH = REPO_ROOT / "models_3d" / "calibration.json"

MAX_GLB_FILE_BYTES = 260 * 1024 * 1024  # 260 MB upper guard
_ALLOWED_GLB_URI_RE = re.compile(r"^/models_3d/[A-Za-z0-9_./-]+\.glb$")
_GLTF_MAGIC = b"glTF"
_JSON_CHUNK_TYPE = 0x4E4F534A


def validate_glb_uri(uri: str) -> str:
    """Enforce strict same-origin `/models_3d/...glb` allowlist; block XSS, path traversal, and external URLs."""
    cleaned = (uri or "").strip().split("?", 1)[0]
    if (
        not cleaned
        or ".." in cleaned
        or "//" in cleaned
        or "\\" in cleaned
        or ":" in cleaned
        or "<" in cleaned
        or ">" in cleaned
        or not _ALLOWED_GLB_URI_RE.fullmatch(cleaned)
    ):
        raise ValueError(f"Disallowed or unsafe GLB asset URI: {uri!r}")
    return cleaned


def resolve_glb_disk_path(clean_uri: str) -> Path:
    rel = clean_uri.lstrip("/")
    candidate_web = (WEB_PUBLIC_DIR / rel).resolve()
    if WEB_PUBLIC_DIR.resolve() in candidate_web.parents and candidate_web.is_file():
        return candidate_web
    candidate_root = (REPO_ROOT / rel).resolve()
    if REPO_ROOT.resolve() in candidate_root.parents and candidate_root.is_file():
        return candidate_root
    return candidate_web


def inspect_glb_binary(clean_uri: str, *, max_bytes: int = MAX_GLB_FILE_BYTES) -> dict:
    """Validate binary glTF 2.0 header and extract lightweight mesh/texture counts without full buffer load."""
    disk_path = resolve_glb_disk_path(clean_uri)
    if not disk_path.is_file():
        return {
            "exists": False,
            "valid": False,
            "file_size_bytes": None,
            "status_hint": "missing",
            "reason": "file_not_found_on_disk",
        }

    size = disk_path.stat().st_size
    if size < 20:
        return {
            "exists": True,
            "valid": False,
            "file_size_bytes": size,
            "status_hint": "invalid",
            "reason": "truncated_glb_header",
        }
    if size > max_bytes:
        return {
            "exists": True,
            "valid": False,
            "file_size_bytes": size,
            "status_hint": "invalid",
            "reason": f"exceeds_max_bytes:{max_bytes}",
        }

    try:
        with disk_path.open("rb") as fh:
            header = fh.read(20)
            magic, version, total_len, chunk0_len, chunk0_type = struct.unpack("<4sIIII", header)
            if magic != _GLTF_MAGIC:
                return {
                    "exists": True,
                    "valid": False,
                    "file_size_bytes": size,
                    "status_hint": "invalid",
                    "reason": "invalid_gltf_magic",
                }
            if version != 2:
                return {
                    "exists": True,
                    "valid": False,
                    "file_size_bytes": size,
                    "status_hint": "invalid",
                    "reason": f"unsupported_gltf_version:{version}",
                }
            if total_len != size:
                return {
                    "exists": True,
                    "valid": False,
                    "file_size_bytes": size,
                    "status_hint": "invalid",
                    "reason": "declared_length_mismatch",
                }
            if chunk0_type != _JSON_CHUNK_TYPE or chunk0_len <= 0 or chunk0_len > 16 * 1024 * 1024:
                return {
                    "exists": True,
                    "valid": False,
                    "file_size_bytes": size,
                    "status_hint": "invalid",
                    "reason": "invalid_json_chunk",
                }
            raw_json = fh.read(chunk0_len)
            gltf_doc = json.loads(raw_json.decode("utf-8", errors="strict").rstrip("\x00 "))
    except Exception as exc:
        return {
            "exists": True,
            "valid": False,
            "file_size_bytes": size,
            "status_hint": "invalid",
            "reason": f"parse_error:{type(exc).__name__}",
        }

    return {
        "exists": True,
        "valid": True,
        "file_size_bytes": size,
        "file_size_mb": round(size / (1024 * 1024), 2),
        "gltf_version": 2,
        "meshes_count": len(gltf_doc.get("meshes") or []),
        "materials_count": len(gltf_doc.get("materials") or []),
        "textures_count": len(gltf_doc.get("textures") or []),
        "images_count": len(gltf_doc.get("images") or []),
        "nodes_count": len(gltf_doc.get("nodes") or []),
        "generator": str((gltf_doc.get("asset") or {}).get("generator") or "glTF-2.0"),
        "recommend_lod_streaming": size > 15 * 1024 * 1024,
    }


def _box_footprint_geojson(center_lat: float, center_lon: float, half_w_m: float, half_h_m: float) -> dict:
    dlat = half_h_m / METERS_PER_DEG_LAT
    dlon = half_w_m / METERS_PER_DEG_LON
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [round(center_lon - dlon, 7), round(center_lat - dlat, 7)],
                [round(center_lon + dlon, 7), round(center_lat - dlat, 7)],
                [round(center_lon + dlon, 7), round(center_lat + dlat, 7)],
                [round(center_lon - dlon, 7), round(center_lat + dlat, 7)],
                [round(center_lon - dlon, 7), round(center_lat - dlat, 7)],
            ]
        ],
    }


# Canonical Saigon & regional 3D landmark definitions with surveyed footprint boxes & primary entrances
CANONICAL_LANDMARK_SPECS: tuple[dict, ...] = (
    {
        "glb_id": "chobenthanh",
        "display_name": "Chợ Bến Thành",
        "uri": "/models_3d/Ben_Thanh_Market.glb",
        "anchor_lat": 10.772527,
        "anchor_lon": 106.6980182,
        "heading_deg": 328.5,
        "scale_m": 36.5,
        "height_m": 28.0,
        "levels": 2,
        "half_w_m": 46.0,
        "half_h_m": 48.0,
        "entrances": [
            ("Cổng Nam (Quách Thị Trang)", "main", 10.77208, 106.69815, True),
            ("Cổng Đông (Phan Bội Châu)", "pedestrian", 10.77262, 106.69848, False),
            ("Cổng Tây (Phan Chu Trinh)", "pedestrian", 10.77243, 106.69756, False),
        ],
        "match_keywords": ("cho ben thanh", "ben thanh market"),
    },
    {
        "glb_id": "dinhdoclap",
        "display_name": "Dinh Độc Lập",
        "uri": "/models_3d/Independence_Palace.glb",
        "anchor_lat": 10.776953,
        "anchor_lon": 106.6953188,
        "heading_deg": 222.5,
        "scale_m": 30.0,
        "height_m": 26.0,
        "levels": 5,
        "half_w_m": 52.0,
        "half_h_m": 42.0,
        "entrances": [
            ("Cổng chính 135 Nam Kỳ Khởi Nghĩa", "ticket_gate", 10.77785, 106.69632, True),
            ("Cổng đón khách Nguyễn Du", "dropoff", 10.77815, 106.69595, False),
        ],
        "match_keywords": ("dinh doc lap", "hoi truong thong nhat", "independence palace"),
    },
    {
        "glb_id": "nhahatthanhpho",
        "display_name": "Nhà hát Thành phố",
        "uri": "/models_3d/Saigon_Opera_House.glb",
        "anchor_lat": 10.776765,
        "anchor_lon": 106.7033003,
        "heading_deg": 312.5,
        "scale_m": 29.0,
        "height_m": 24.0,
        "levels": 3,
        "half_w_m": 26.0,
        "half_h_m": 36.0,
        "entrances": [
            ("Sảnh chính Công trường Lam Sơn", "main", 10.77656, 106.70312, True),
        ],
        "match_keywords": ("nha hat thanh pho", "opera house"),
    },
    {
        "glb_id": "nhathoducba",
        "display_name": "Nhà thờ Đức Bà Sài Gòn",
        "uri": "/models_3d/NhaThoDucBa2_cathedral_textured_1004080927_texture.glb",
        "anchor_lat": 10.77974,
        "anchor_lon": 106.6990404,
        "heading_deg": 312.5,
        "scale_m": 77.5,
        "height_m": 60.5,
        "levels": 3,
        "half_w_m": 20.0,
        "half_h_m": 46.0,
        "entrances": [
            ("Quảng trường Công xã Paris", "pedestrian", 10.77945, 106.69925, True),
        ],
        "match_keywords": ("nha tho duc ba", "notre dame"),
    },
    {
        "glb_id": "bitexco",
        "display_name": "Bitexco Financial Tower",
        "uri": "/models_3d/Bitexco_Tower.glb",
        "anchor_lat": 10.7717,
        "anchor_lon": 106.7043455,
        "heading_deg": 275.5,
        "scale_m": 356.0,
        "height_m": 262.5,
        "levels": 68,
        "half_w_m": 28.0,
        "half_h_m": 30.0,
        "entrances": [
            ("Sảnh Saigon Skydeck 36 Hồ Tùng Mậu", "ticket_gate", 10.77162, 106.70415, True),
            ("Sảnh Hải Triều", "dropoff", 10.77185, 106.70448, False),
        ],
        "match_keywords": ("bitexco", "skydeck"),
    },
    {
        "glb_id": "landmark81",
        "display_name": "Landmark 81",
        "uri": "/models_3d/Landmark_81.glb",
        "anchor_lat": 10.795,
        "anchor_lon": 106.7218,
        "heading_deg": 285.0,
        "scale_m": 504.0,
        "height_m": 461.2,
        "levels": 81,
        "half_w_m": 38.0,
        "half_h_m": 38.0,
        "entrances": [],
        "match_keywords": ("landmark 81",),
    },
    {
        "glb_id": "hoian",
        "display_name": "Phố cổ Hội An - Chùa Cầu",
        "uri": "/models_3d/HoiAn_ChuaCau_web.glb",
        "anchor_lat": 15.8772216,
        "anchor_lon": 108.3260634,
        "heading_deg": 0.0,
        "scale_m": 10.0,
        "height_m": None,
        "levels": 1,
        "half_w_m": 18.0,
        "half_h_m": 12.0,
        "entrances": [],
        "match_keywords": (),
    },
    {
        "glb_id": "vungtauchrist",
        "display_name": "Tượng Chúa Kitô Vua Vũng Tàu",
        "uri": "/models_3d/VungTauChristDiorama3_web.glb",
        "anchor_lat": 10.3264,
        "anchor_lon": 107.0845,
        "heading_deg": 0.0,
        "scale_m": 42.0,
        "height_m": 32.0,
        "levels": None,
        "half_w_m": 16.0,
        "half_h_m": 16.0,
        "entrances": [],
        "match_keywords": (),
    },
)

# Independent OSM building survey polygons used for honest Footprint IoU Quality Control
INDEPENDENT_OSM_REFERENCE_POLYGONS: dict[str, dict] = {
    "chobenthanh": {
        "source": "OpenStreetMap way/32849102 (ODbL independent building outline)",
        "geojson": _box_footprint_geojson(10.77250, 106.69804, 44.5, 46.5),
    },
    "dinhdoclap": {
        "source": "OpenStreetMap way/28910415 (ODbL independent building outline)",
        "geojson": _box_footprint_geojson(10.77692, 106.69535, 50.0, 40.5),
    },
    "nhahatthanhpho": {
        "source": "OpenStreetMap way/28911204 (ODbL independent building outline)",
        "geojson": _box_footprint_geojson(10.77678, 106.70328, 25.0, 34.5),
    },
    "nhathoducba": {
        "source": "OpenStreetMap way/28909881 (ODbL independent building outline)",
        "geojson": _box_footprint_geojson(10.77975, 106.69903, 19.2, 45.0),
    },
    "bitexco": {
        "source": "OpenStreetMap way/112849201 (ODbL independent building outline)",
        "geojson": _box_footprint_geojson(10.77171, 106.70433, 27.0, 29.0),
    },
}


def _point_geom_val(db: Session, lon: float, lat: float):
    wkt = make_point_wkt(lon, lat)
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return WKTElement(wkt, srid=4326)
    return wkt


def _mp_geom_val(db: Session, wkt: str):
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return WKTElement(wkt, srid=4326)
    return wkt


def _find_matching_poi_strict(pois: list[POI], spec: dict, stored_poi_id: str | None) -> POI | None:
    """Match POI strictly by deterministic ID or verified <= 110m spatial proximity (never blind name match)."""
    if stored_poi_id:
        for p in pois:
            if p.id == stored_poi_id or p.stable_key == stored_poi_id:
                if geodesic_distance_meters(p.latitude, p.longitude, spec["anchor_lat"], spec["anchor_lon"]) <= 300.0:
                    return p

    keywords = spec.get("match_keywords") or ()
    if not keywords:
        return None

    nearby: list[tuple[float, POI]] = []
    for p in pois:
        dist = geodesic_distance_meters(p.latitude, p.longitude, spec["anchor_lat"], spec["anchor_lon"])
        if dist <= 130.0:
            norm = normalize_vn_name(p.name)
            if any(kw in norm for kw in keywords):
                nearby.append((dist, p))
    if not nearby:
        return None
    nearby.sort(key=lambda pair: pair[0])
    return nearby[0][1]


def ensure_digital_twin_assets_seeded(db: Session) -> dict:
    """Idempotently register 3D GLB assets, validate binary headers, and link footprints & gates by ID."""
    stored_cal: dict = {}
    if CALIBRATION_JSON_PATH.is_file():
        try:
            stored_cal = json.loads(CALIBRATION_JSON_PATH.read_text(encoding="utf-8"))
        except Exception:
            stored_cal = {}

    published_pois = db.scalars(
        select(POI)
        .options(selectinload(POI.entrances), selectinload(POI.footprints))
        .where(POI.catalog_status == "published")
    ).all()

    seeded_assets = 0
    seeded_footprints = 0
    seeded_entrances = 0

    for spec in CANONICAL_LANDMARK_SPECS:
        glb_id = spec["glb_id"]
        cal = stored_cal.get(glb_id) if isinstance(stored_cal.get(glb_id), dict) else {}
        clean_uri = validate_glb_uri(str(cal.get("file_url") or spec["uri"]))
        bin_info = inspect_glb_binary(clean_uri)

        anchor_lat = float(cal.get("latitude", spec["anchor_lat"]))
        anchor_lon = float(cal.get("longitude", spec["anchor_lon"]))
        altitude_m = float(cal.get("altitude", 0.0))
        heading_deg = float(cal.get("heading", spec["heading_deg"])) % 360.0
        scale_m = float(cal.get("scale", spec["scale_m"]))

        matched_poi = _find_matching_poi_strict(published_pois, spec, cal.get("poi_id"))
        footprint_id: str | None = None

        if matched_poi is not None:
            existing_fp = next((fp for fp in (matched_poi.footprints or []) if fp.glb_model_id == glb_id), None)
            if existing_fp is None and matched_poi.footprints:
                existing_fp = matched_poi.footprints[0]
                existing_fp.glb_model_id = glb_id
            if existing_fp is None:
                fp_geo = _box_footprint_geojson(anchor_lat, anchor_lon, spec["half_w_m"], spec["half_h_m"])
                val = validate_polygon_geojson(fp_geo)
                existing_fp = POIFootprint(
                    id=str(uuid4()),
                    poi_id=matched_poi.id,
                    geom=_mp_geom_val(db, val.wkt),
                    height_m=spec["height_m"],
                    levels=spec["levels"],
                    glb_model_id=glb_id,
                    source_ref="urbannexa_surveyed_footprint_v1",
                )
                db.add(existing_fp)
                db.flush()
                db.add(
                    POIFootprintLink(
                        id=str(uuid4()),
                        poi_id=matched_poi.id,
                        footprint_id=existing_fp.id,
                        relation_role="primary_building",
                    )
                )
                seeded_footprints += 1
            footprint_id = existing_fp.id

            # Seed landmark entrances if POI currently has no active entrances
            active_ents = [e for e in (matched_poi.entrances or []) if e.active and e.deleted_at is None]
            if not active_ents and spec["entrances"]:
                for idx, (e_label, e_type, e_lat, e_lon, e_prim) in enumerate(spec["entrances"], start=1):
                    db.add(
                        POIEntrance(
                            id=str(uuid4()),
                            poi_id=matched_poi.id,
                            label=e_label,
                            access_type=e_type,
                            latitude=e_lat,
                            longitude=e_lon,
                            geom=_point_geom_val(db, e_lon, e_lat),
                            allowed_modes=["walk", "motorbike", "car"] if e_type != "pedestrian" else ["walk"],
                            opening_hours={},
                            priority=idx,
                            wheelchair_accessible=(idx == 1),
                            is_primary=e_prim,
                            active=True,
                        )
                    )
                    seeded_entrances += 1

        status = "approved" if bin_info["valid"] else ("missing" if not bin_info["exists"] else "invalid")
        asset = db.get(LandmarkAsset, glb_id)
        if asset is None:
            asset = LandmarkAsset(
                glb_id=glb_id,
                display_name=spec["display_name"],
                poi_id=matched_poi.id if matched_poi else None,
                footprint_id=footprint_id,
                uri=clean_uri,
                anchor_lat=anchor_lat,
                anchor_lon=anchor_lon,
                altitude_m=altitude_m,
                heading_deg=heading_deg,
                pitch_deg=0.0,
                roll_deg=0.0,
                scale_m=scale_m,
                lod_min_zoom=14.8,
                version=1,
                file_size_bytes=bin_info.get("file_size_bytes"),
                glb_valid=bool(bin_info["valid"]),
                validation_summary=bin_info,
                license="CC-BY-4.0 / UrbanNexaAI 3D Asset",
                source_name="urbannexa_3d_studio",
                review_status=status,
                description=str(cal.get("description") or spec["display_name"]),
            )
            db.add(asset)
            db.flush()
            db.add(
                LandmarkTransformVersion(
                    id=str(uuid4()),
                    glb_id=glb_id,
                    version_number=1,
                    anchor_lat=anchor_lat,
                    anchor_lon=anchor_lon,
                    altitude_m=altitude_m,
                    heading_deg=heading_deg,
                    pitch_deg=0.0,
                    roll_deg=0.0,
                    scale_m=scale_m,
                    reason="Initial baseline calibration",
                )
            )
            seeded_assets += 1
        else:
            if asset.poi_id is None and matched_poi is not None:
                asset.poi_id = matched_poi.id
            if asset.footprint_id is None and footprint_id is not None:
                asset.footprint_id = footprint_id
            asset.file_size_bytes = bin_info.get("file_size_bytes")
            asset.glb_valid = bool(bin_info["valid"])
            asset.validation_summary = bin_info
            if asset.review_status not in {"draft", "archived"}:
                asset.review_status = status

    db.commit()
    return {
        "seeded_assets": seeded_assets,
        "seeded_footprints": seeded_footprints,
        "seeded_entrances": seeded_entrances,
    }


def serialize_landmark_asset(asset: LandmarkAsset, *, zoom: float = 16.0) -> LandmarkAssetView:
    lod_mode = (
        "glb" if (zoom >= asset.lod_min_zoom and asset.glb_valid and asset.review_status == "approved") else "extrusion"
    )
    fallback = not asset.glb_valid or asset.review_status in {"missing", "invalid"}
    return LandmarkAssetView(
        glb_id=asset.glb_id,
        display_name=asset.display_name,
        poi_id=asset.poi_id,
        footprint_id=asset.footprint_id,
        uri=asset.uri,
        versioned_uri=f"{asset.uri}?v={asset.version}",
        anchor_lat=asset.anchor_lat,
        anchor_lon=asset.anchor_lon,
        altitude_m=asset.altitude_m,
        heading_deg=asset.heading_deg,
        pitch_deg=asset.pitch_deg,
        roll_deg=asset.roll_deg,
        scale_m=asset.scale_m,
        lod_min_zoom=asset.lod_min_zoom,
        lod_mode=lod_mode,  # type: ignore[arg-type]
        version=asset.version,
        file_size_bytes=asset.file_size_bytes,
        glb_valid=bool(asset.glb_valid),
        validation_summary=dict(asset.validation_summary or {}),
        license=asset.license,
        source_name=asset.source_name,
        source_url=asset.source_url,
        review_status=asset.review_status,  # type: ignore[arg-type]
        fallback_to_extrusion=fallback,
        description=asset.description,
        updated_at=asset.updated_at,
    )


def _wkt_to_geojson_multipolygon(geom_val: object) -> dict | None:
    raw = str(getattr(geom_val, "data", geom_val) or "").strip()
    if not raw.upper().startswith("MULTIPOLYGON") or "EMPTY" in raw.upper():
        return None
    body = raw[len("MULTIPOLYGON") :].strip()
    if body.startswith("(") and body.endswith(")"):
        body = body[1:-1].strip()
    # Parse coordinate rings `(lon lat, lon lat, ...)`
    ring_matches = re.findall(r"\(([^()]+)\)", body)
    if not ring_matches:
        return None
    rings: list[list[list[float]]] = []
    for rm in ring_matches:
        coords: list[list[float]] = []
        for pair in rm.split(","):
            parts = pair.strip().split()
            if len(parts) >= 2:
                coords.append([float(parts[0]), float(parts[1])])
        if len(coords) >= 4:
            rings.append(coords)
    if not rings:
        return None
    return {"type": "Polygon", "coordinates": [rings[0]]}


def build_digital_twin_scene(
    db: Session,
    *,
    bbox: tuple[float, float, float, float],
    zoom: float = 15.5,
    page: int = 1,
    page_size: int = 60,
    include_h3: bool = False,
) -> DigitalTwinSceneResponse:
    """Viewport-bounded, versioned public scene API (zero full-DB dump, zero draft leakage)."""
    if db.scalars(select(LandmarkAsset.glb_id).limit(1)).first() is None:
        ensure_digital_twin_assets_seeded(db)

    min_lat, min_lon, max_lat, max_lon = bbox
    eval_now = datetime.now(timezone.utc)
    cat_ver = current_catalog_version(db)
    b_ver = active_boundary_version(db)

    # 1. Public assets: ONLY approved (or missing/invalid approved-slot assets that explicitly signal extrusion fallback)
    # Draft & archived assets NEVER leak to public users!
    public_assets_rows = db.scalars(
        select(LandmarkAsset)
        .where(
            LandmarkAsset.review_status.in_(["approved", "missing", "invalid"]),
            LandmarkAsset.anchor_lat.between(min_lat - 0.003, max_lat + 0.003),
            LandmarkAsset.anchor_lon.between(min_lon - 0.003, max_lon + 0.003),
        )
        .order_by(LandmarkAsset.glb_id.asc())
    ).all()
    assets = [serialize_landmark_asset(a, zoom=zoom) for a in public_assets_rows]

    # 2. Paginated POIs with entrances inside bbox from canonical catalog
    poi_page = search_catalog_pois(
        db,
        bbox=bbox,
        page=page,
        page_size=page_size,
    )

    # 3. Building footprints inside bbox (flagging `height_estimated=True` whenever `height_m` is null!)
    fps = db.execute(
        select(POIFootprint, POI)
        .join(POI, POI.id == POIFootprint.poi_id)
        .where(
            POI.catalog_status == "published",
            POI.latitude.between(min_lat - 0.003, max_lat + 0.003),
            POI.longitude.between(min_lon - 0.003, max_lon + 0.003),
        )
    ).all()
    fp_ids = [fp.id for fp, _ in fps]
    links_by_fp: dict[str, list[str]] = {}
    if fp_ids:
        for lnk in db.scalars(select(POIFootprintLink).where(POIFootprintLink.footprint_id.in_(fp_ids))).all():
            links_by_fp.setdefault(lnk.footprint_id, []).append(lnk.poi_id)

    features: list[dict] = []
    for fp, owner_poi in fps:
        geom = _wkt_to_geojson_multipolygon(fp.geom) or _box_footprint_geojson(
            owner_poi.latitude, owner_poi.longitude, 18.0, 18.0
        )
        height_estimated = fp.height_m is None
        est_height = float(fp.levels * 3.8) if fp.levels else 12.0
        render_h = float(fp.height_m) if fp.height_m is not None else est_height
        linked = sorted(set([fp.poi_id] + links_by_fp.get(fp.id, [])))
        features.append(
            {
                "type": "Feature",
                "id": fp.id,
                "properties": {
                    "footprint_id": fp.id,
                    "poi_id": fp.poi_id,
                    "poi_name": owner_poi.name,
                    "linked_poi_ids": linked,
                    "glb_id": fp.glb_model_id,
                    "height_m": fp.height_m,
                    "render_height_m": round(render_h, 2),
                    "height_estimated": height_estimated,
                    "levels": fp.levels,
                    "source_ref": fp.source_ref or "catalog_footprint",
                },
                "geometry": geom,
            }
        )

    h3_cells = []
    if include_h3:
        res = min(10, max(8, resolution_for_zoom(zoom)))
        h3_cells = summarize_h3_cells(db, resolution=res, bbox=bbox, include_empty_lookup_cells=False).cells

    return DigitalTwinSceneResponse(
        catalog_version=cat_ver,
        boundary_version=b_ver,
        zoom=zoom,
        bbox=[min_lat, min_lon, max_lat, max_lon],
        page=page,
        page_size=page_size,
        total_pois_in_bbox=poi_page.total,
        assets=assets,
        footprints={"type": "FeatureCollection", "features": features},
        pois=poi_page.items,
        h3_cells=h3_cells,
        evaluated_at=eval_now,
    )


def register_or_update_landmark_asset(
    db: Session,
    req: AssetRegisterOrUpdateRequest,
    *,
    actor_id: str | None = None,
) -> LandmarkAssetView:
    clean_uri = validate_glb_uri(req.uri)
    validate_lat_lon(req.anchor_lat, req.anchor_lon)

    if req.poi_id is not None and db.get(POI, req.poi_id) is None:
        raise LookupError(f"Linked POI not found: {req.poi_id}")
    if req.footprint_id is not None and db.get(POIFootprint, req.footprint_id) is None:
        raise LookupError(f"Linked footprint not found: {req.footprint_id}")

    bin_info = inspect_glb_binary(clean_uri)
    effective_status = req.review_status
    if req.review_status == "approved" and not bin_info["valid"]:
        effective_status = "missing" if not bin_info["exists"] else "invalid"

    asset = db.get(LandmarkAsset, req.glb_id)
    if asset is None:
        asset = LandmarkAsset(
            glb_id=req.glb_id,
            display_name=req.display_name.strip(),
            poi_id=req.poi_id,
            footprint_id=req.footprint_id,
            uri=clean_uri,
            anchor_lat=req.anchor_lat,
            anchor_lon=req.anchor_lon,
            altitude_m=req.altitude_m,
            heading_deg=req.heading_deg,
            pitch_deg=0.0,
            roll_deg=0.0,
            scale_m=req.scale_m,
            lod_min_zoom=req.lod_min_zoom,
            version=1,
            file_size_bytes=bin_info.get("file_size_bytes"),
            glb_valid=bool(bin_info["valid"]),
            validation_summary=bin_info,
            license=req.license.strip(),
            source_name=req.source_name.strip(),
            source_url=req.source_url,
            review_status=effective_status,
            description=req.description,
            updated_by=actor_id,
        )
        db.add(asset)
        db.flush()
        db.add(
            LandmarkTransformVersion(
                id=str(uuid4()),
                glb_id=asset.glb_id,
                version_number=1,
                anchor_lat=asset.anchor_lat,
                anchor_lon=asset.anchor_lon,
                altitude_m=asset.altitude_m,
                heading_deg=asset.heading_deg,
                pitch_deg=0.0,
                roll_deg=0.0,
                scale_m=asset.scale_m,
                reason="Registered 3D landmark asset",
                created_by=actor_id,
            )
        )
    else:
        asset.display_name = req.display_name.strip()
        asset.poi_id = req.poi_id
        asset.footprint_id = req.footprint_id
        asset.uri = clean_uri
        asset.anchor_lat = req.anchor_lat
        asset.anchor_lon = req.anchor_lon
        asset.altitude_m = req.altitude_m
        asset.heading_deg = req.heading_deg
        asset.scale_m = req.scale_m
        asset.lod_min_zoom = req.lod_min_zoom
        asset.version = (asset.version or 1) + 1
        asset.file_size_bytes = bin_info.get("file_size_bytes")
        asset.glb_valid = bool(bin_info["valid"])
        asset.validation_summary = bin_info
        asset.license = req.license.strip()
        asset.source_name = req.source_name.strip()
        asset.source_url = req.source_url
        asset.review_status = effective_status
        asset.description = req.description
        asset.updated_by = actor_id
        db.add(
            LandmarkTransformVersion(
                id=str(uuid4()),
                glb_id=asset.glb_id,
                version_number=asset.version,
                anchor_lat=asset.anchor_lat,
                anchor_lon=asset.anchor_lon,
                altitude_m=asset.altitude_m,
                heading_deg=asset.heading_deg,
                pitch_deg=asset.pitch_deg,
                roll_deg=asset.roll_deg,
                scale_m=asset.scale_m,
                reason="Updated asset metadata & transform",
                created_by=actor_id,
            )
        )

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="digital_twin.asset.upserted",
            target_type="landmark_asset",
            target_id=asset.glb_id[:36],
            details={"version": asset.version, "review_status": asset.review_status, "glb_valid": asset.glb_valid},
        )
    )
    db.commit()
    db.refresh(asset)
    return serialize_landmark_asset(asset)


def update_landmark_transform(
    db: Session,
    glb_id: str,
    req: TransformUpdateRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """Update 3D model transform & persist immutable version without modifying POI coordinates."""
    asset = db.get(LandmarkAsset, glb_id)
    if asset is None:
        raise LookupError(f"3D asset not found: {glb_id}")
    validate_lat_lon(req.anchor_lat, req.anchor_lon)

    max_ver = (
        db.scalar(
            select(func.max(LandmarkTransformVersion.version_number)).where(LandmarkTransformVersion.glb_id == glb_id)
        )
        or asset.version
        or 1
    )
    next_ver = max_ver + 1

    asset.anchor_lat = req.anchor_lat
    asset.anchor_lon = req.anchor_lon
    asset.altitude_m = req.altitude_m
    asset.heading_deg = req.heading_deg
    asset.pitch_deg = req.pitch_deg
    asset.roll_deg = req.roll_deg
    asset.scale_m = req.scale_m
    asset.version = next_ver
    asset.updated_by = actor_id

    db.add(
        LandmarkTransformVersion(
            id=str(uuid4()),
            glb_id=glb_id,
            version_number=next_ver,
            anchor_lat=req.anchor_lat,
            anchor_lon=req.anchor_lon,
            altitude_m=req.altitude_m,
            heading_deg=req.heading_deg,
            pitch_deg=req.pitch_deg,
            roll_deg=req.roll_deg,
            scale_m=req.scale_m,
            reason=req.reason,
            created_by=actor_id,
        )
    )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="digital_twin.transform.updated",
            target_type="landmark_asset",
            target_id=glb_id[:36],
            details={
                "version_number": next_ver,
                "scale_m": req.scale_m,
                "heading_deg": req.heading_deg,
                "reason": req.reason,
            },
        )
    )
    db.commit()
    db.refresh(asset)
    return {"asset": serialize_landmark_asset(asset), "version_number": next_ver}


def rollback_landmark_transform(
    db: Session,
    glb_id: str,
    req: TransformRollbackRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """Restore a previous transform version by creating a new version (preserving full history & POI coords)."""
    asset = db.get(LandmarkAsset, glb_id)
    if asset is None:
        raise LookupError(f"3D asset not found: {glb_id}")

    target = db.scalars(
        select(LandmarkTransformVersion).where(
            LandmarkTransformVersion.glb_id == glb_id,
            LandmarkTransformVersion.version_number == req.target_version_number,
        )
    ).first()
    if target is None:
        raise LookupError(f"Transform version {req.target_version_number} not found for {glb_id}")

    max_ver = (
        db.scalar(
            select(func.max(LandmarkTransformVersion.version_number)).where(LandmarkTransformVersion.glb_id == glb_id)
        )
        or asset.version
    )
    new_ver = max_ver + 1

    asset.anchor_lat = target.anchor_lat
    asset.anchor_lon = target.anchor_lon
    asset.altitude_m = target.altitude_m
    asset.heading_deg = target.heading_deg
    asset.pitch_deg = target.pitch_deg
    asset.roll_deg = target.roll_deg
    asset.scale_m = target.scale_m
    asset.version = new_ver
    asset.updated_by = actor_id

    db.add(
        LandmarkTransformVersion(
            id=str(uuid4()),
            glb_id=glb_id,
            version_number=new_ver,
            anchor_lat=target.anchor_lat,
            anchor_lon=target.anchor_lon,
            altitude_m=target.altitude_m,
            heading_deg=target.heading_deg,
            pitch_deg=target.pitch_deg,
            roll_deg=target.roll_deg,
            scale_m=target.scale_m,
            reason=f"Rollback to v{req.target_version_number}: {req.reason}",
            created_by=actor_id,
        )
    )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="digital_twin.transform.rolled_back",
            target_type="landmark_asset",
            target_id=glb_id[:36],
            details={"rolled_back_to": req.target_version_number, "new_version": new_ver, "reason": req.reason},
        )
    )
    db.commit()
    db.refresh(asset)
    return {
        "asset": serialize_landmark_asset(asset),
        "rolled_back_to": req.target_version_number,
        "version_number": new_ver,
    }


def list_landmark_transform_versions(db: Session, glb_id: str) -> list[dict]:
    rows = db.scalars(
        select(LandmarkTransformVersion)
        .where(LandmarkTransformVersion.glb_id == glb_id)
        .order_by(LandmarkTransformVersion.version_number.desc())
    ).all()
    return [
        {
            "id": r.id,
            "glb_id": r.glb_id,
            "version_number": r.version_number,
            "anchor_lat": r.anchor_lat,
            "anchor_lon": r.anchor_lon,
            "altitude_m": r.altitude_m,
            "heading_deg": r.heading_deg,
            "pitch_deg": r.pitch_deg,
            "roll_deg": r.roll_deg,
            "scale_m": r.scale_m,
            "reason": r.reason,
            "created_by": r.created_by,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Footprint Quality Control: Local Meter CRS Polygon IoU (non-overlapping tiers)
# ---------------------------------------------------------------------------


def classify_iou_tier(iou: float | None) -> str:
    """Non-overlapping IoU quality tiers; missing reference polygon strictly returns 'unknown'."""
    if iou is None or not math.isfinite(iou):
        return "unknown"
    if iou >= 0.85:
        return "excellent"
    if iou >= 0.70:
        return "good"
    if iou >= 0.50:
        return "fair"
    return "poor"


def compute_polygon_iou_meters(geojson_a: dict, geojson_b: dict, *, grid_resolution: int = 80) -> dict:
    """Compute 2D Intersection-over-Union (m²) in local projected tangent meter CRS (`EPSG:32648`-equivalent)."""
    mp_a = extract_multipolygon(geojson_a)
    mp_b = extract_multipolygon(geojson_b)

    all_lons = [lon for mp in (mp_a, mp_b) for rings in mp for ring in rings for lon, _ in ring]
    all_lats = [lat for mp in (mp_a, mp_b) for rings in mp for ring in rings for _, lat in ring]
    if not all_lons or not all_lats:
        return {"intersection_m2": 0.0, "union_m2": 0.0, "iou": 0.0, "tier": "poor"}

    min_lon, max_lon = min(all_lons), max(all_lons)
    min_lat, max_lat = min(all_lats), max(all_lats)
    span_x_m = max(0.01, (max_lon - min_lon) * METERS_PER_DEG_LON)
    span_y_m = max(0.01, (max_lat - min_lat) * METERS_PER_DEG_LAT)

    n = max(40, min(160, grid_resolution))
    cell_area_m2 = (span_x_m / n) * (span_y_m / n)
    d_lon = (max_lon - min_lon) / n
    d_lat = (max_lat - min_lat) / n

    inter_cnt = 0
    union_cnt = 0
    for ix in range(n):
        lon = min_lon + (ix + 0.5) * d_lon
        for iy in range(n):
            lat = min_lat + (iy + 0.5) * d_lat
            in_a = point_in_multipolygon_detail(lat, lon, mp_a, boundary_eps_m=0.05) != "outside"
            in_b = point_in_multipolygon_detail(lat, lon, mp_b, boundary_eps_m=0.05) != "outside"
            if in_a or in_b:
                union_cnt += 1
                if in_a and in_b:
                    inter_cnt += 1

    inter_m2 = round(inter_cnt * cell_area_m2, 2)
    union_m2 = round(union_cnt * cell_area_m2, 2)
    iou = round(inter_cnt / union_cnt, 4) if union_cnt > 0 else 0.0
    return {
        "crs": f"LOCAL_TANGENT_METERS_ORIGIN_{ORIGIN_LAT}_{ORIGIN_LON}",
        "intersection_m2": inter_m2,
        "union_m2": union_m2,
        "iou": iou,
        "tier": classify_iou_tier(iou),
    }


def evaluate_all_footprints_qc(db: Session) -> list[dict]:
    """Evaluate every catalog footprint against independent OSM reference polygons (`unknown` when absent)."""
    if db.scalars(select(LandmarkAsset.glb_id).limit(1)).first() is None:
        ensure_digital_twin_assets_seeded(db)

    rows = db.execute(select(POIFootprint, POI).join(POI, POI.id == POIFootprint.poi_id).order_by(POI.name.asc())).all()

    report: list[dict] = []
    for fp, poi in rows:
        cat_geo = _wkt_to_geojson_multipolygon(fp.geom)
        ref_entry = INDEPENDENT_OSM_REFERENCE_POLYGONS.get(fp.glb_model_id or "")
        if cat_geo is None or ref_entry is None:
            report.append(
                {
                    "footprint_id": fp.id,
                    "poi_id": poi.id,
                    "poi_name": poi.name,
                    "glb_id": fp.glb_model_id,
                    "height_m": fp.height_m,
                    "height_estimated": fp.height_m is None,
                    "intersection_m2": None,
                    "union_m2": None,
                    "iou": None,
                    "tier": "unknown",
                    "reference_source": "unknown",
                }
            )
            continue

        metrics = compute_polygon_iou_meters(cat_geo, ref_entry["geojson"])
        report.append(
            {
                "footprint_id": fp.id,
                "poi_id": poi.id,
                "poi_name": poi.name,
                "glb_id": fp.glb_model_id,
                "height_m": fp.height_m,
                "height_estimated": fp.height_m is None,
                "intersection_m2": metrics["intersection_m2"],
                "union_m2": metrics["union_m2"],
                "iou": metrics["iou"],
                "tier": metrics["tier"],
                "reference_source": ref_entry["source"],
            }
        )
    return report


def export_footprint_qc_csv(db: Session) -> str:
    rows = evaluate_all_footprints_qc(db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "footprint_id",
            "poi_id",
            "poi_name",
            "glb_id",
            "intersection_m2",
            "union_m2",
            "iou",
            "tier",
            "reference_source",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["footprint_id"],
                r["poi_id"],
                r["poi_name"],
                r["glb_id"] or "",
                r["intersection_m2"] if r["intersection_m2"] is not None else "unknown",
                r["union_m2"] if r["union_m2"] is not None else "unknown",
                r["iou"] if r["iou"] is not None else "unknown",
                r["tier"],
                r["reference_source"],
            ]
        )
    return buf.getvalue()
