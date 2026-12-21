"""Rebuild the small OSM routing extract from the pinned Geofabrik snapshot (osmium==4.4.0)."""

import argparse
import hashlib
import json
from pathlib import Path

import osmium as osm

SOURCE = "https://download.geofabrik.de/asia/vietnam/vietnam-261216.osm.pbf"
SHA256 = "305e3ffa8dee6cbc35b8926debe1d70632bac7406c6670e60e161449b74e4a35"
# West, south, east, north. Buffer around the pilot wards, including bridge approaches.
BBOX = (106.665, 10.740, 106.730, 10.810)


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def extract(source: Path, output: Path):
    if sha256(source) != SHA256:
        raise ValueError("Expected the verified snapshot from " + SOURCE)
    output.mkdir(parents=True, exist_ok=True)
    pbf = output / "pilot.osm.pbf"
    with osm.io.Reader(str(source)) as reader:
        timestamp = reader.header().get("osmosis_replication_timestamp")
    west, south, east, north = (round(x * 10_000_000) for x in BBOX)
    # Two streaming passes keep only local IDs in RAM, even on a laptop.
    inside = set()
    for node in osm.FileProcessor(source, osm.osm.NODE):
        pos = node.location
        if west <= pos.x <= east and south <= pos.y <= north:
            inside.add(node.id)
    print(f"Found {len(inside)} nodes in the pilot buffer", flush=True)
    ways = set()
    restrictions = 0
    objects = osm.FileProcessor(source, osm.osm.WAY | osm.osm.RELATION).with_filter(
        osm.filter.KeyFilter("highway", "restriction", "restriction:foot")
    )
    # Keep complete ways, tags on referenced nodes (e.g. barriers), and local restrictions.
    with osm.BackReferenceWriter(pbf, source, remove_tags=False) as writer:
        for obj in objects:
            if obj.is_way() and "highway" in obj.tags:
                if any(n.ref in inside for n in obj.nodes):
                    writer.add_way(obj)
                    ways.add(obj.id)
            elif obj.is_relation() and obj.tags.get("type") == "restriction":
                refs = [m.ref for m in obj.members if m.type == "w"]
                if refs and all(ref in ways for ref in refs):
                    writer.add_relation(obj)
                    restrictions += 1
    manifest = {
        "attribution": "© OpenStreetMap contributors",
        "license": "ODbL-1.0",
        "license_url": "https://www.openstreetmap.org/copyright",
        "source_url": SOURCE,
        "source_sha256": SHA256,
        "osm_timestamp": timestamp,
        "bbox": BBOX,
        "highway_ways": len(ways),
        "turn_restrictions": restrictions,
        "extract_sha256": sha256(pbf),
    }
    (output / "source.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="A fresh output directory")
    args = parser.parse_args()
    extract(args.source, args.output)
