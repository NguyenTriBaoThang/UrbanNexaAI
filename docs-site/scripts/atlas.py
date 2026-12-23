"""Build the offline docs scene from repository data. Requires numpy, shapely."""
import json
import math
from pathlib import Path
import random
import struct

import numpy as np
from shapely.geometry import LineString, box, Point
from shapely.ops import unary_union
from shapely.affinity import rotate
from shapely.prepared import prep

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs-site/public/city"
OUT.mkdir(exist_ok=True)
CENTER = 106.699, 10.776


def local(lon, lat):
    return [round((lon - CENTER[0]) * 109370, 1), round((CENTER[1] - lat) * 110610, 1)]


def model(stem, name, grid):
    # The source GLBs each contain a single indexed mesh with an identity transform.
    path = next((ROOT / "apps/web/public/models_3d").glob(stem + "*.glb"))
    with path.open("rb") as f:
        assert f.read(4) == b"glTF"
        f.seek(12)
        size, _ = struct.unpack("<II", f.read(8))
        meta = json.loads(f.read(size))
        start = f.tell() + 8

        def array(i, kind, dim):
            acc = meta["accessors"][i]
            view = meta["bufferViews"][acc["bufferView"]]
            assert "byteStride" not in view and acc["componentType"] == (5126 if kind == "f4" else 5125)
            f.seek(start + view.get("byteOffset", 0) + acc.get("byteOffset", 0))
            return np.fromfile(f, dtype=kind, count=acc["count"] * dim)

        primitive = meta["meshes"][0]["primitives"][0]
        pos = array(primitive["attributes"]["POSITION"], "f4", 3).reshape((-1, 3))
        indices = array(primitive["indices"], "u4", 1)
    pos -= pos.min(axis=0)
    pos /= pos.max()
    # Weld vertices into a spatial grid. Keep the centroid instead of snapping to cell corners.
    x, y, z = (pos * grid).astype("i4").T
    _, keys = np.unique(x + (grid + 1) * (y + z * (grid + 1)), return_inverse=True)
    counts = np.bincount(keys)
    vertices = np.column_stack([np.bincount(keys, weights=v) / counts for v in pos.T])
    faces = keys[indices].reshape((-1, 3))
    a, b, c = faces.T
    faces = faces[(a != b) & (a != c) & (b != c)]
    assert len(vertices) < 65536
    with (OUT / (name + ".bin")).open("wb") as data:
        data.write(struct.pack("<I", len(vertices)))
        (vertices * 65535).round().astype("<u2").tofile(data)
        faces.astype("<u2").tofile(data)
    print(name, len(vertices), len(faces), flush=True)


def city():
    folder = ROOT / "docs/baselines/artifacts"
    bike = json.loads((folder / "m2-01-hcmc.geojson").read_bytes())
    walk = json.loads((folder / "m2-04-walking.geojson").read_bytes())["features"][0]
    paths = []
    for route in (bike, walk):
        p = route["properties"]
        paths.append(dict(points=[local(*pair) for pair in route["geometry"]["coordinates"]],
                          meters=p["distance_m"], minutes=p.get("duration_min") or p["duration_sec"] / 60))
    bounds = box(-650, -590, 650, 590)
    # Only the saved Goong route and project landmarks shape the home illustration.
    # The pedestrian fixture belongs to the optional comparison in the route viewer.
    clear = [LineString(paths[0]["points"]).buffer(16)]
    assets = json.loads((ROOT / "data/portable/city-catalog.json").read_bytes())["tables"]["landmark_assets"]
    sites = {}
    for a in assets:
        name = a["display_name"]
        if name.startswith(("Bitexco", "Chợ Bến", "Dinh Độc", "Nhà thờ", "Nhà hát")):
            key = next(key for key in ("Bitexco", "Dinh", "Chợ", "Nhà thờ", "Nhà hát") if name.startswith(key))
            x, z = local(a["anchor_lon"], a["anchor_lat"])
            sites[key] = [x, z]
            clear.append(Point(x, z).buffer({"Bitexco": 54, "Dinh": 140, "Chợ": 88}.get(key, 62)))
    free = prep(bounds.difference(unary_union(clear)))
    # Deterministic, decorative groups of blocks. Gaps do not represent a street network.
    rng = random.Random(2718)
    buildings = []
    angle = math.radians(-43)
    ca, sa = math.cos(angle), math.sin(angle)
    for i in range(-34, 35):
        for j in range(-34, 35):
            if i % 5 == 0 or j % 6 == 0 or rng.random() < 0.06:
                continue
            x, z = round(26*(i*ca-j*sa)), round(26*(j*ca+i*sa))
            if not free.contains(Point(x, z)):
                continue
            if -410 < x < -155 and -230 < z < -120:
                continue
            width, depth = rng.randrange(16, 26), rng.randrange(14, 26)
            if not free.contains(rotate(box(x-width*.4, z-depth*.4, x+width*.4, z+depth*.4), -43)):
                continue
            h = int(10 + rng.random()**2 * 39)
            if rng.random() < .047 and x > -260:
                h += rng.randrange(30, 95)
            buildings.append([x, z, width, depth, h])
    print(len(buildings), sites, flush=True)
    for path, data in ((OUT / "district.json", dict(buildings=buildings)),
                       (ROOT / "docs-site/src/atlas/routes.json", dict(motorbike=paths[0], sites=sites)),
                       (ROOT / "docs-site/src/atlas/walking.json", paths[1])):
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    city()
    for args in [("Bitexco", "tower", 125), ("Ben_Thanh", "market", 63),
                 ("NhaThoDucBa2", "cathedral", 81), ("Independence", "palace", 52),
                 ("Saigon_Opera", "opera", 53)]:
        model(*args)
