"""Build one versioned, pedestrian-only Valhalla graph from the local OSM extract."""

import hashlib
import json
import os
import subprocess
import sys
import sysconfig
from pathlib import Path

import valhalla

ROOT = Path(__file__).resolve().parent
TILES = ROOT / "tiles"
MANIFEST = ROOT / "network.json"
OPTIONS = {"include_pedestrian": True, "include_driving": False, "include_bicycle": False}
PROFILE = {"costing": "pedestrian", "costing_options": {"pedestrian": {"walking_speed": 5.0}}}
CUTOFF_M = 35


def config():
    result = valhalla.get_config(tile_extract="", tile_dir=TILES)
    result["mjolnir"].update(OPTIONS, max_cache_size=128_000_000)
    result["mjolnir"]["data_processing"]["use_admin_db"] = False
    result["loki"]["actions"] = ["route", "status"]
    return result


def build():
    source = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
    pbf = ROOT / "pilot.osm.pbf"
    with pbf.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != source["extract_sha256"]:
        raise ValueError("Extract does not match source.json")
    TILES.mkdir(exist_ok=False)
    cfg = ROOT / "build.json"
    cfg.write_text(json.dumps(config()), encoding="utf-8")
    os.environ["PATH"] = sysconfig.get_path("scripts") + os.pathsep + os.environ.get("PATH", "")
    subprocess.run(
        [sys.executable, "-m", "valhalla", "valhalla_build_tiles", "-c", str(cfg), "-j", "1", str(pbf)],
        check=True,
    )
    if not any(TILES.rglob("*.gph")):
        raise RuntimeError("Valhalla did not build any tiles")
    # The version describes inputs, not the local filesystem timestamps.
    definition = {
        "extract_sha256": digest,
        "engine": valhalla.__version__,
        "options": OPTIONS,
        "profile": PROFILE,
        "cutoff_m": CUTOFF_M,
    }
    suffix = hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()[:16]
    release = {
        **source,
        **definition,
        "network_version": f"hcmc-{source['osm_timestamp'][:10]}-{suffix}",
    }
    MANIFEST.write_text(json.dumps(release, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(release["network_version"])


if __name__ == "__main__":
    build()
