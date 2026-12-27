from app.models.entities import POI
from tests.helpers import bearer_for, make_user

BASE = "/api/admin/geo-catalog"


def test_map_layers_are_private_and_have_no_contact_data(client, db_session, sample_experience):
    traveler = bearer_for(make_user(db_session, "traveler"))
    admin = bearer_for(make_user(db_session, "admin"))
    for suffix in ("/h3/reference", "/h3/points"):
        assert client.get(BASE + suffix).status_code == 401
        assert client.get(BASE + suffix, headers=traveler).status_code == 403
    reference = client.get(BASE + "/h3/reference", headers=admin)
    assert reference.status_code == 200
    data = reference.json()
    assert "ODbL" in data["attribution"]
    assert len({point["id"] for point in data["places"]}) == len(data["places"]) == 5037
    assert all(
        set(p) == {"id", "name", "lat", "lon", "category", "subtype", "address", "hours"} for p in data["places"]
    )
    assert len(data["roads"]) == 5115
    assert all(len(r["coordinates"]) >= 2 for r in data["roads"])
    rows = client.get(BASE + "/h3/points", headers=admin).json()
    assert [p["id"] for p in rows] == [sample_experience.poi.id]
    assert "details" not in rows[0]


def test_h3_import_keeps_source_and_never_publishes_or_duplicates(client, db_session):
    headers = bearer_for(make_user(db_session, "admin"))
    draft = {
        "name": "Synthetic QA cafe",
        "category": "cafe",
        "latitude": 10.776,
        "longitude": 106.7,
        "source_url": "https://www.openstreetmap.org/node/123",
        "source_attribution": "© OpenStreetMap contributors · ODbL 1.0",
    }
    saved = client.post(BASE + "/pois/draft", json=draft, headers=headers)
    assert saved.status_code == 200
    point_id = saved.json()["poi_id"]
    assert client.post(BASE + "/pois/draft", json=draft, headers=headers).status_code == 409
    assert client.get("/api/catalog/pois", params={"id": point_id}).json()["total"] == 0
    rows = client.get(BASE + "/h3/points", headers=headers).json()
    assert len(rows) == 1 and rows[0]["status"] == "draft"
    detail = client.get(BASE + "/pois", params={"id": point_id}, headers=headers).json()["items"][0]
    assert client.get(BASE + "/pois", headers=headers).json()["total"] == 0
    assert detail["source_attribution"] == draft["source_attribution"]
    assert detail["id"] == point_id
    edit = {**draft, "poi_id": point_id, "latitude": 10.78, "expected_revision": 99}
    assert client.post(BASE + "/pois/draft", json=edit, headers=headers).status_code == 409
    edit["expected_revision"] = rows[0]["revision"]
    assert client.post(BASE + "/pois/draft", json=edit, headers=headers).status_code == 200
    assert db_session.get(POI, point_id).latitude == draft["latitude"]


def test_h3_relocation_waits_for_review_and_keeps_unedited_fields(client, db_session, sample_experience):
    poi = sample_experience.poi
    poi.aliases = ["Original"]
    poi.description = "Keep me"
    user = make_user(db_session, "admin")
    headers = bearer_for(user)
    before = poi.latitude
    draft = {
        "poi_id": poi.id,
        "expected_revision": poi.data_revision,
        "name": poi.name,
        "category": poi.category,
        "latitude": before + 0.012,
        "longitude": poi.longitude,
    }
    result = client.post(BASE + "/pois/draft", json=draft, headers=headers)
    assert result.status_code == 200
    version = result.json()["draft_version_number"]
    assert db_session.get(POI, poi.id).latitude == before
    publish = {"expected_revision": draft["expected_revision"], "version_number": version}
    approved = client.post(f"{BASE}/pois/{poi.id}/publish", json=publish, headers=headers)
    assert approved.status_code == 200
    db_session.refresh(poi)
    assert poi.latitude == draft["latitude"]
    assert poi.aliases == ["Original"]
    assert poi.description == "Keep me"
    assert poi.h3_r9 == result.json()["preview"]["new_h3_r9"]
