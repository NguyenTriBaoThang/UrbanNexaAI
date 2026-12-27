"""Build Vietnam 34 post-2025 provinces GeoJSON (simplified for web + full metadata) and seed DB boundaries."""

from __future__ import annotations

import json
import math
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path
from uuid import uuid4

API_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = API_DIR.parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.entities import AdministrativeBoundary, AdministrativeUnit
from app.services.catalog_boundaries import normalize_vn_name
from app.services.catalog_h3_geometry import validate_polygon_geojson

RAW_GEOJSON_PATH = REPO_ROOT / "data" / "boundaries" / "vn_34_provinces_2025_raw.geojson"
MANIFEST_PATH = REPO_ROOT / "apps" / "web" / "public" / "images" / "provinces" / "manifest_170_anh.json"
WEB_OUT_PATH = REPO_ROOT / "apps" / "web" / "public" / "data" / "vn_34_provinces_2025.geojson"
API_OUT_PATH = API_DIR / "data" / "vn_34_provinces_2025.geojson"
HOCGIS_MD_DIR = Path(r"d:\HOCGIS\Bien_Tap_DVHC_VietNam_2025\01_Cap_Tinh_34")

VN34_BOUNDARY_VERSION = "vn-34-provinces-2025.1"

# Official 2025 GSO / QD 19/2025/QD-TTg codes & macro regions
PROVINCE_REGION: dict[str, str] = {
    "01": "Bắc Bộ", "04": "Bắc Bộ", "08": "Bắc Bộ", "11": "Bắc Bộ", "12": "Bắc Bộ",
    "14": "Bắc Bộ", "15": "Bắc Bộ", "19": "Bắc Bộ", "20": "Bắc Bộ", "22": "Bắc Bộ",
    "24": "Bắc Bộ", "25": "Bắc Bộ", "31": "Bắc Bộ", "33": "Bắc Bộ", "37": "Bắc Bộ",
    "38": "Trung Bộ", "40": "Trung Bộ", "42": "Trung Bộ", "44": "Trung Bộ", "46": "Trung Bộ",
    "48": "Trung Bộ", "51": "Trung Bộ", "52": "Trung Bộ", "56": "Trung Bộ", "66": "Trung Bộ",
    "68": "Trung Bộ",
    "75": "Nam Bộ", "79": "Nam Bộ", "80": "Nam Bộ", "82": "Nam Bộ", "86": "Nam Bộ",
    "91": "Nam Bộ", "92": "Nam Bộ", "96": "Nam Bộ",
}

MUNICIPALITY_CODES = {"01", "31", "46", "48", "79", "92"}


def norm_province_key(text: str) -> str:
    raw = unicodedata.normalize("NFKD", (text or "").strip().lower())
    stripped = "".join(ch for ch in raw if not unicodedata.combining(ch)).replace("đ", "d")
    stripped = re.sub(r"^(thanh pho|tp\.?|tinh)\s+", "", stripped)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", stripped).split())


def perp_dist(pt: list[float], a: list[float], b: list[float]) -> float:
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    if dx == 0.0 and dy == 0.0:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    t = max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    px = a[0] + t * dx
    py = a[1] + t * dy
    return math.hypot(pt[0] - px, pt[1] - py)


def rdp(points: list[list[float]], eps: float) -> list[list[float]]:
    if len(points) <= 3:
        return points
    stack = [(0, len(points) - 1)]
    keep = [False] * len(points)
    keep[0] = True
    keep[-1] = True
    while stack:
        start, end = stack.pop()
        max_d = -1.0
        idx = -1
        a, b = points[start], points[end]
        for i in range(start + 1, end):
            d = perp_dist(points[i], a, b)
            if d > max_d:
                max_d = d
                idx = i
        if max_d > eps and idx != -1:
            keep[idx] = True
            stack.append((start, idx))
            stack.append((idx, end))
    return [points[i] for i, flag in enumerate(keep) if flag]


def ring_area_deg2(ring: list[list[float]]) -> float:
    if len(ring) < 4:
        return 0.0
    area = 0.0
    for i in range(len(ring) - 1):
        area += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    return abs(area) * 0.5


def simplify_ring(ring: list[list[float]], eps: float) -> list[list[float]]:
    if len(ring) <= 5:
        out = [[round(p[0], 4), round(p[1], 4)] for p in ring]
    else:
        open_pts = ring[:-1] if ring[0] == ring[-1] else ring
        mid = len(open_pts) // 2
        part1 = rdp(open_pts[: mid + 1], eps)
        part2 = rdp(open_pts[mid:] + [open_pts[0]], eps)
        merged = part1[:-1] + part2
        if len(merged) < 4:
            merged = [open_pts[0], open_pts[len(open_pts) // 3], open_pts[(2 * len(open_pts)) // 3], open_pts[0]]
        out = [[round(p[0], 4), round(p[1], 4)] for p in merged]
    if out[0] != out[-1]:
        out.append(out[0])
    return out


def simplify_geometry(geom: dict, eps: float = 0.0065) -> tuple[dict, list[float], list[float]]:
    gtype = geom["type"]
    polys = [geom["coordinates"]] if gtype == "Polygon" else geom["coordinates"]

    scored: list[tuple[float, list[list[list[float]]]]] = []
    all_lons: list[float] = []
    all_lats: list[float] = []
    main_poly_coords: list[list[float]] = []
    max_area = -1.0

    for poly in polys:
        outer = poly[0]
        area = ring_area_deg2(outer)
        scored.append((area, poly))
        if area > max_area:
            max_area = area
            main_poly_coords = outer

    scored.sort(key=lambda pair: pair[0], reverse=True)
    kept_polys: list[list[list[list[float]]]] = []
    for idx, (area, poly) in enumerate(scored):
        # Always keep main landmass + significant islands (Phu Quoc, Con Dao, Cat Ba, Ly Son, etc.)
        if idx > 0 and area < 0.00018 and idx >= 12:
            continue
        simp_rings: list[list[list[float]]] = []
        for r_idx, ring in enumerate(poly):
            if r_idx > 0 and ring_area_deg2(ring) < 0.0004:
                continue
            sr = simplify_ring(ring, eps if area > 0.01 else eps * 0.45)
            if len(sr) >= 4:
                simp_rings.append(sr)
                if r_idx == 0:
                    for lon, lat in sr:
                        all_lons.append(lon)
                        all_lats.append(lat)
        if simp_rings:
            kept_polys.append(simp_rings)

    bbox = [round(min(all_lats), 4), round(min(all_lons), 4), round(max(all_lats), 4), round(max(all_lons), 4)]
    # Centroid from largest landmass outer ring for clean label placement
    c_lon = sum(p[0] for p in main_poly_coords) / max(1, len(main_poly_coords))
    c_lat = sum(p[1] for p in main_poly_coords) / max(1, len(main_poly_coords))
    centroid = [round(c_lat, 4), round(c_lon, 4)]

    if len(kept_polys) == 1:
        return {"type": "Polygon", "coordinates": kept_polys[0]}, bbox, centroid
    return {"type": "MultiPolygon", "coordinates": kept_polys}, bbox, centroid


def load_hocgis_summaries() -> dict[str, str]:
    summaries: dict[str, str] = {}
    if not HOCGIS_MD_DIR.is_dir():
        return summaries
    for md in HOCGIS_MD_DIR.glob("*.md"):
        text = md.read_text(encoding="utf-8", errors="ignore")
        # Extract province name from first heading or filename
        stem = re.sub(r"^\d+_(?:TP|Tinh)_", "", md.stem).replace("_", " ")
        key = norm_province_key(stem)
        # Extract first substantial paragraph under "Giới thiệu" / Khối 2
        m = re.search(r"##\s*(?:2\.|Khối 2|GIỚI THIỆU)[^\n]*\n+(.*?)(?:\n##|\Z)", text, flags=re.I | re.S)
        body = m.group(1) if m else text
        for para in re.split(r"\n\s*\n", body):
            clean = re.sub(r"[#>*`_]+", "", para).strip()
            clean = re.sub(r"\s+", " ", clean)
            if len(clean) >= 120 and not clean.lower().startswith(("nguồn", "mục tiêu", "|", "-")):
                summaries[key] = clean[:460].rsplit(" ", 1)[0] + ("…" if len(clean) > 460 else "")
                break
    return summaries


def main() -> None:
    if not RAW_GEOJSON_PATH.is_file():
        raise FileNotFoundError(f"Raw GeoJSON not found: {RAW_GEOJSON_PATH}")

    raw_gj = json.loads(RAW_GEOJSON_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.is_file() else []
    summaries = load_hocgis_summaries()

    photos_by_key: dict[str, list[dict]] = {}
    code_by_key: dict[str, str] = {}
    canonical_name_by_key: dict[str, str] = {}
    for row in manifest:
        k = norm_province_key(row["province"])
        code = str(row.get("admin_code") or "").zfill(2)
        if k == "ha noi":
            code = "01"  # Official GSO 2025 code (sheet uses 02)
        code_by_key[k] = code
        canonical_name_by_key[k] = row["province"]
        photos_by_key.setdefault(k, []).append(
            {
                "id": row.get("image_id"),
                "landmark": row.get("landmark_vi"),
                "url": "/images/provinces/" + str(row.get("rel_path", "")).replace("\\", "/"),
                "is_cover": bool(row.get("is_cover")),
                "license": row.get("license"),
                "author": row.get("author"),
                "source_url": row.get("source_page_url"),
            }
        )

    out_features: list[dict] = []
    seen_codes: set[str] = set()

    for idx, feat in enumerate(raw_gj["features"]):
        props = dict(feat["properties"] or {})

        # QA fix: feature index 9 (Ma="31", bbox in Mekong Delta 10.13-10.97N, 105.19-106.82E)
        # was mislabeled as "Lạng Sơn" in the upstream Free-GIS-Data file; it is Tỉnh Đồng Tháp.
        if props.get("Ma") == "31" and norm_province_key(props.get("TinhThanh", "")) == "lang son":
            props["TinhThanh"] = "Đồng Tháp"
            props["Loai"] = "Tỉnh"
            props["SapNhap"] = "Đồng Tháp, Tiền Giang"
            props["SoXa"] = 102
            props["Dtich_km2"] = 5938.6
            props["DanSo_ng"] = 4370046
            props["MD_ngkm2"] = 735.9

        key = norm_province_key(props.get("TinhThanh", ""))
        code = code_by_key.get(key) or str(props.get("Ma") or idx + 1).zfill(2)
        full_name = canonical_name_by_key.get(key) or f"{props.get('Loai', 'Tỉnh')} {props.get('TinhThanh', '')}".strip()
        short_name = re.sub(r"^(Thành phố|Tỉnh)\s+", "", full_name).strip()
        if key == "ho chi minh":
            full_name = "Thành phố Hồ Chí Minh"
            short_name = "TP. Hồ Chí Minh"

        if code in seen_codes:
            raise ValueError(f"Duplicate province code {code} for {full_name}")
        seen_codes.add(code)

        raw_sap_nhap = str(props.get("SapNhap") or short_name).strip()
        merged_from = [s.strip() for s in raw_sap_nhap.split(",") if s.strip()]
        is_merged = len(merged_from) > 1
        unit_type = "Thành phố trực thuộc TW" if code in MUNICIPALITY_CODES else "Tỉnh"
        region = PROVINCE_REGION.get(code, "Việt Nam")
        photos = photos_by_key.get(key, [])
        summary = summaries.get(key) or (
            f"{full_name} được hợp nhất từ {raw_sap_nhap} theo Nghị quyết 202/2025/QH15."
            if is_merged
            else f"{full_name} giữ nguyên địa giới hành chính cấp tỉnh theo Nghị quyết 202/2025/QH15."
        )

        simp_geom, bbox, centroid = simplify_geometry(feat["geometry"], eps=0.0065)
        out_features.append(
            {
                "type": "Feature",
                "id": code,
                "properties": {
                    "code": code,
                    "name": full_name,
                    "short_name": short_name,
                    "unit_type": unit_type,
                    "region": region,
                    "is_merged": is_merged,
                    "merged_from": merged_from,
                    "merged_label": raw_sap_nhap,
                    "ward_count": int(round(float(props.get("SoXa") or 0))),
                    "area_km2": round(float(props.get("Dtich_km2") or 0), 1),
                    "population": int(round(float(props.get("DanSo_ng") or 0))),
                    "density_per_km2": round(float(props.get("MD_ngkm2") or 0), 1),
                    "bbox": bbox,
                    "centroid": centroid,
                    "summary": summary,
                    "cover_photo": photos[0]["url"] if photos else None,
                    "photos": photos,
                },
                "geometry": simp_geom,
            }
        )

    out_features.sort(key=lambda f: f["properties"]["code"])
    fc = {
        "type": "FeatureCollection",
        "name": "vietnam_34_provinces_2025",
        "boundary_version": VN34_BOUNDARY_VERSION,
        "resolution_ref": "Nghị quyết 202/2025/QH15 (12/06/2025)",
        "source": "Free-GIS-Data (Post-2025) + Danh mục 170 ảnh Wikimedia/Pexels 34 tỉnh thành",
        "features": out_features,
    }

    WEB_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    API_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(fc, ensure_ascii=False, separators=(",", ":"))
    WEB_OUT_PATH.write_text(payload, encoding="utf-8")
    API_OUT_PATH.write_text(payload, encoding="utf-8")
    print(f"WROTE_GEOJSON features={len(out_features)} size_kb={round(len(payload.encode('utf-8')) / 1024, 1)}")

    # Seed into administrative_units & administrative_boundaries (without overriding active HCMC pilot version)
    db = SessionLocal()
    try:
        units_created = 0
        boundaries_created = 0
        for feat in out_features:
            p = feat["properties"]
            code = p["code"]
            unit = db.scalars(
                select(AdministrativeUnit).where(
                    AdministrativeUnit.code == code,
                    AdministrativeUnit.level == "province",
                )
            ).first()
            if unit is None:
                unit = AdministrativeUnit(
                    id=f"unit-vn34-{code}",
                    code=code,
                    name=p["name"],
                    normalized_name=normalize_vn_name(p["name"]),
                    level="province",
                    parent_id=None,
                    status="active",
                    valid_from=date(2025, 7, 1),
                    source_name="nq_202_2025_qh15",
                    metadata_json={
                        "region": p["region"],
                        "unit_type": p["unit_type"],
                        "is_merged": p["is_merged"],
                        "merged_from": p["merged_from"],
                        "area_km2": p["area_km2"],
                        "population": p["population"],
                        "ward_count": p["ward_count"],
                    },
                )
                db.add(unit)
                db.flush()
                units_created += 1

            existing_b = db.scalars(
                select(AdministrativeBoundary).where(
                    AdministrativeBoundary.admin_unit_id == unit.id,
                    AdministrativeBoundary.boundary_version == VN34_BOUNDARY_VERSION,
                )
            ).first()
            if existing_b is None:
                val = validate_polygon_geojson(feat["geometry"])
                min_lat, min_lon, max_lat, max_lon = val.bbox
                db.add(
                    AdministrativeBoundary(
                        id=str(uuid4()),
                        admin_unit_id=unit.id,
                        boundary_version=VN34_BOUNDARY_VERSION,
                        geom=val.wkt if val.is_valid else "MULTIPOLYGON EMPTY",
                        geojson=feat["geometry"],
                        bbox_min_lat=min_lat,
                        bbox_min_lon=min_lon,
                        bbox_max_lat=max_lat,
                        bbox_max_lon=max_lon,
                        crs="EPSG:4326",
                        source_name="vn_34_provinces_2025_geojson",
                        license="Open GIS / Wikimedia CC",
                        validation_status="valid" if val.is_valid else "quarantined_invalid",
                        validation_errors=val.errors,
                        valid_from=date(2025, 7, 1),
                        is_active=False,  # Keep HCMC pilot 4-ward version as default active pilot boundary
                    )
                )
                boundaries_created += 1

        db.commit()
        print(f"DB_SEEDED_VN34 units_created={units_created} boundaries_created={boundaries_created}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
