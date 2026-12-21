"""Internal pedestrian endpoint. The graph and the returned revision ship in the same image."""

import json
from threading import Lock
from typing import Literal

import valhalla
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from graph import CUTOFF_M, MANIFEST, PROFILE, config
from pydantic import BaseModel, ConfigDict, Field
from valhalla.midgard.utils import decode_polyline

network = json.loads(MANIFEST.read_text(encoding="utf-8"))
if network["engine"] != valhalla.__version__ or network["profile"] != PROFILE or network["cutoff_m"] != CUTOFF_M:
    raise RuntimeError("Rebuild the graph for the current Valhalla profile")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
actor = valhalla.Actor(config())
lock = Lock()  # A single Actor is not shared between simultaneous calls.
version = network["network_version"]


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90, strict=True)
    lon: float = Field(ge=-180, le=180, strict=True)


class WalkingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    locations: tuple[Location, Location]
    costing: Literal["pedestrian"]
    include_maneuvers: bool = False


class MatrixRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sources: list[Location] = Field(min_length=1, max_length=25)
    targets: list[Location] = Field(min_length=1, max_length=25)
    costing: Literal["pedestrian"]


def walk(locations: tuple[Location, Location], *, include_maneuvers: bool = False) -> dict:
    with lock:
        trip = actor.route(
            {
                **PROFILE,
                "locations": [
                    {**point.model_dump(), "search_cutoff": CUTOFF_M, "minimum_reachability": 0} for point in locations
                ],
                "units": "kilometers",
                "shape_format": "polyline6",
                "directions_type": "maneuvers" if include_maneuvers else "none",
            }
        )["trip"]
    leg = trip["legs"][0]
    coordinates = decode_polyline(leg["shape"], precision=6, order="lnglat")
    leg["shape"] = {
        "type": "LineString",
        "coordinates": [(round(lon, 6), round(lat, 6)) for lon, lat in coordinates],
    }
    return trip


@app.get("/status")
def status():
    # A live walk checks the tiles and costing, not just the HTTP server.
    try:
        # Across the Saigon River on the Thu Thiem bridge.
        trip = walk((Location(lat=10.788806, lon=106.7167359), Location(lat=10.7822406, lon=106.7202574)))
        if trip["summary"]["length"] <= 0 or len(trip["legs"][0]["shape"]["coordinates"]) < 2:
            raise ValueError("Empty route")
    except (valhalla.ValhallaError, KeyError, IndexError, TypeError, ValueError):
        return JSONResponse({"has_tiles": False}, status_code=503)
    return {
        "has_tiles": True,
        "costing": "pedestrian",
        "version": network["engine"],
        "network_version": version,
        "osm_timestamp": network["osm_timestamp"],
        "bbox": network["bbox"],
        "attribution": network["attribution"],
    }


@app.post("/route")
def route(request: WalkingRequest):
    west, south, east, north = network["bbox"]
    if not all(west <= p.lon <= east and south <= p.lat <= north for p in request.locations):
        return JSONResponse({"network_version": version, "error_code": "OUTSIDE_PILOT"}, status_code=400)
    try:
        trip = walk(request.locations, include_maneuvers=request.include_maneuvers)
    except valhalla.ValhallaError as error:
        # Never pass raw exception text or input coordinates to API clients.
        return JSONResponse({"network_version": version, "error_code": error.code}, status_code=error.http_code)
    return {"network_version": version, "trip": trip}


@app.post("/sources_to_targets")
def sources_to_targets(request: MatrixRequest):
    west, south, east, north = network["bbox"]
    all_pts = [*request.sources, *request.targets]
    if not all(west <= p.lon <= east and south <= p.lat <= north for p in all_pts):
        return JSONResponse({"network_version": version, "error_code": "OUTSIDE_PILOT"}, status_code=400)
    with lock:
        try:
            result = actor.matrix(
                {
                    **PROFILE,
                    "sources": [
                        {**p.model_dump(), "search_cutoff": CUTOFF_M, "minimum_reachability": 0}
                        for p in request.sources
                    ],
                    "targets": [
                        {**p.model_dump(), "search_cutoff": CUTOFF_M, "minimum_reachability": 0}
                        for p in request.targets
                    ],
                    "units": "kilometers",
                }
            )
        except valhalla.ValhallaError as error:
            return JSONResponse({"network_version": version, "error_code": error.code}, status_code=error.http_code)
    return {"network_version": version, "sources_to_targets": result.get("sources_to_targets", [])}
