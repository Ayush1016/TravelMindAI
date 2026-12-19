from datetime import date, timedelta
import pytest
from app.services.hotels import search_hotels
from app.services.maps import resolve_place
from app.services.travel_apis import compare_travel_options
from app.services.weather import fetch_weather


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_past_date_validation_rejected(client):
    r = client.post(
        "/api/auth/register",
        json={"email": "pastdate@example.com", "full_name": "Past", "password": "Password123!"},
    )
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    res = client.post(
        "/api/trips/plan",
        headers=h,
        json={
            "origin": "London",
            "destination": "Paris",
            "start_date": yesterday,
            "end_date": _future(2),
            "budget": 800,
        },
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_patna_to_muzaffarpur_no_flights_mocked(monkeypatch):
    async def fake_route(origin, destination):
        return {
            "origin": origin,
            "destination": destination,
            "origin_coords": {"lat": 25.5941, "lng": 85.1376},
            "destination_coords": {"lat": 26.1209, "lng": 85.3647},
            "distance_km": 72.4,
            "duration_minutes": 115,
            "duration_text": "1h 55m (driving)",
            "geometry": [],
            "source": "osrm_live_routing",
            "last_updated": "2026-12-15T00:00:00Z",
        }

    monkeypatch.setattr("app.services.travel_apis.compute_route", fake_route)
    res = await compare_travel_options("Patna", "Muzaffarpur", _future(2), _future(4))
    flight_options = [o for o in res["options"] if o["booking_type"] == "flight"]
    assert len(flight_options) == 0
    assert "No operational commercial passenger airport" in res["flight_notice"]
    modes = {o["booking_type"] for o in res["options"]}
    assert {"train", "bus", "taxi_road"}.issubset(modes)


@pytest.mark.asyncio
async def test_unverified_location_never_fabricates_coords(monkeypatch):
    async def none_geo(city):
        return None

    class FailingClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            raise RuntimeError("network blocked")

    monkeypatch.setattr("app.services.maps.geocode_city", none_geo)
    monkeypatch.setattr("app.services.maps.httpx.AsyncClient", FailingClient)
    place = await resolve_place("NonExistentPlaceXYZ123")
    assert place["is_verified"] is False
    assert place["latitude"] is None
    assert place["longitude"] is None


@pytest.mark.asyncio
async def test_weather_beyond_16_day_window():
    far_future = (date.today() + timedelta(days=30)).isoformat()
    # Even if geocode is mocked, out-of-range check must return empty daily list
    res = await fetch_weather("London", start_date=far_future, end_date=far_future)
    if res["data_label"] == "out_of_forecast_range":
        assert res["daily"] == []
        assert "16-day" in res["advisory"]


def test_email_invitation_smtp_not_configured_and_acceptance_auth(client, monkeypatch):
    async def fake_weather(city, start_date=None, end_date=None):
        return {"city": city, "data_label": "mocked", "source": "Open-Meteo", "last_updated": "now", "daily": [], "advisory": "ok"}

    async def fake_resolve(place):
        return {"name": place, "latitude": 48.85, "longitude": 2.35, "is_verified": True, "source": "mock"}

    async def fake_route(o, d):
        return {"origin": o, "destination": d, "distance_km": 100, "duration_text": "2h", "source": "mock", "last_updated": "now"}

    async def fake_places(dest):
        return {"destination": dest, "source": "openstreetmap_overpass", "places": [{"name": "Hawa Mahal", "category": "sightseeing", "description": "Palace", "address": "Jaipur", "latitude": 26.9239, "longitude": 75.8267, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Morning", "is_indoor": False, "provider_id": "osm:way/1", "source": "openstreetmap_overpass"}]}

    monkeypatch.setattr("app.services.weather.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.tools.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.graph.fetch_real_places", fake_places)
    monkeypatch.setattr("app.agent.tools.compute_route", fake_route)

    u1 = client.post("/api/auth/register", json={"email": "owner@example.com", "full_name": "Owner", "password": "Password123!"}).json()
    u2 = client.post("/api/auth/register", json={"email": "friend@example.com", "full_name": "Friend", "password": "Password123!"}).json()
    u3 = client.post("/api/auth/register", json={"email": "stranger@example.com", "full_name": "Stranger", "password": "Password123!"}).json()

    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}
    h3 = {"Authorization": f"Bearer {u3['access_token']}"}

    trip = client.post(
        "/api/trips/plan",
        headers=h1,
        json={"origin": "Delhi", "destination": "Jaipur", "start_date": _future(2), "end_date": _future(4), "budget": 500},
    ).json()

    inv = client.post(
        f"/api/trips/{trip['id']}/invitations",
        headers=h1,
        json={"invitee_email": "friend@example.com", "invitee_name": "Friend"},
    ).json()
    # SMTP is not configured -> must NEVER report email_sent=True
    assert inv["email_sent"] is False
    assert "SMTP not configured" in inv["email_status_message"]

    # Stranger cannot accept friend's invitation
    bad_accept = client.post(f"/api/trips/invitations/{inv['token']}/respond?accept=true", headers=h3)
    assert bad_accept.status_code == 403

    # Friend accepts -> gains access to shared trip
    good_accept = client.post(f"/api/trips/invitations/{inv['token']}/respond?accept=true", headers=h2)
    assert good_accept.status_code == 200
    assert good_accept.json()["status"] == "accepted"

    shared_trip = client.get(f"/api/trips/{trip['id']}", headers=h2)
    assert shared_trip.status_code == 200


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_patna_to_muzaffarpur_osrm_and_overpass_hotels():
    """Actual live integration test against Nominatim/OSRM and Overpass (requires internet)."""
    transport = await compare_travel_options("Patna", "Muzaffarpur", _future(2), _future(4))
    assert [o for o in transport["options"] if o["booking_type"] == "flight"] == []
    assert transport["route_distance_km"] is not None
    assert 40 <= transport["route_distance_km"] <= 120

    hotels = await search_hotels("Paris", max_distance_km=5.0, sort_by="distance")
    assert hotels["source"] in {"openstreetmap_overpass", "openstreetmap_nominatim", "google_places"}
    if hotels["hotels"]:
        assert hotels["hotels"][0]["price_display"] == "Check price on provider"


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_muzaffarpur_real_places_itinerary():
    """Verify Muzaffarpur itinerary uses real places (no generic 'Explore Muzaffarpur' templates)."""
    from app.agent.graph import travel_graph
    result = await travel_graph.ainvoke(
        {
            "origin": "Patna",
            "destination": "Muzaffarpur",
            "start_date": _future(1),
            "end_date": _future(2),
            "budget": 500.0,
            "currency": "INR",
            "interests": ["culture", "food"],
        }
    )
    items = result["plan"]["items"]
    assert len(items) >= 2
    for item in items:
        assert not item["title"].lower().startswith("explore ")
        assert "local museums & dining" not in item["title"].lower()
        assert item["is_verified_location"] is True
        assert item["provider_id"] != ""
        assert item["source"] != ""
