import pytest
from app.services.maps import check_streetview_availability, compute_itinerary_route


def test_streetview_check_unconfigured_fallback(client):
    reg = client.post(
        "/api/auth/register",
        json={"email": "sv@example.com", "full_name": "SV User", "password": "Password123!"},
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}
    # Buddha Smriti Museum coordinates
    res = client.get("/api/tools/streetview-check?lat=25.6056733&lng=85.136587", headers=h)
    assert res.status_code == 200
    body = res.json()
    assert body["available"] is False
    assert "25.6056733,85.136587" in body["interactive_url"]
    assert "<svg" not in body.get("reason", "").lower()


@pytest.mark.asyncio
async def test_streetview_with_mocked_api_key_coverage_and_no_coverage(monkeypatch):
    class FakeResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            if params["location"].startswith("25.6056733"):
                return FakeResp({"status": "OK", "pano_id": "PANO123", "date": "2024-03"})
            return FakeResp({"status": "ZERO_RESULTS"})

    class FakeSettings:
        google_maps_api_key = "test-browser-key"

    monkeypatch.setattr("app.services.maps.get_settings", lambda: FakeSettings())
    monkeypatch.setattr("app.services.maps.httpx.AsyncClient", FakeClient)

    ok_res = await check_streetview_availability(25.6056733, 85.136587)
    assert ok_res["available"] is True
    assert ok_res["pano_id"] == "PANO123"

    no_cov = await check_streetview_availability(0.0, 0.0)
    assert no_cov["available"] is False
    assert "ZERO_RESULTS" in no_cov["reason"]


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_multi_stop_itinerary_route_osrm():
    waypoints = [(48.8566, 2.3522), (48.8606, 2.3376), (48.8584, 2.2945)]
    route = await compute_itinerary_route(waypoints)
    assert route["distance_km"] > 0
    assert len(route["geometry"]) >= 2
    assert route["source"] == "osrm_visit_order"
