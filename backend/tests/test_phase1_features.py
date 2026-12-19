from datetime import date, timedelta
import pytest
from app.models import PackingItem
from app.services.hotels import search_hotels
from app.services.maps import search_nearby_places


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_activity_crud_validation_and_packing_generation(client, db_session, monkeypatch):
    async def fake_weather(city, start_date=None, end_date=None):
        return {
            "city": city,
            "data_label": "mocked",
            "source": "Open-Meteo",
            "last_updated": "2026-12-15T00:00:00Z",
            "daily": [{"date": _future(2), "temp_max_c": 10.0, "temp_min_c": 4.0, "is_rain_alert": True}],
            "advisory": "Rainy and cold.",
        }

    async def fake_resolve(place):
        return {"name": place, "latitude": 48.8566, "longitude": 2.3522, "is_verified": True, "source": "mock"}

    async def fake_route(o, d):
        return {"origin": o, "destination": d, "distance_km": 300, "duration_text": "4h", "source": "mock", "last_updated": "now"}

    async def fake_places(dest):
        return {
            "destination": dest,
            "source": "openstreetmap_overpass",
            "places": [
                {"name": "Musée d'Orsay", "category": "sightseeing", "description": "Museum", "address": "Paris", "latitude": 48.86, "longitude": 2.326, "opening_hours": "", "estimated_duration_mins": 90, "best_time": "Morning", "is_indoor": True, "provider_id": "osm:way/1", "source": "openstreetmap_overpass"},
            ],
        }

    monkeypatch.setattr("app.services.weather.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.tools.fetch_weather", fake_weather)
    monkeypatch.setattr("app.services.maps.resolve_place", fake_resolve)
    monkeypatch.setattr("app.routers.trips.resolve_place", fake_resolve)
    monkeypatch.setattr("app.agent.graph.fetch_real_places", fake_places)
    monkeypatch.setattr("app.agent.tools.compute_route", fake_route)
    monkeypatch.setattr("app.services.travel_apis.compute_route", fake_route)

    reg = client.post(
        "/api/auth/register",
        json={"email": "phase1@example.com", "full_name": "Phase1 User", "password": "Password123!"},
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}

    trip = client.post(
        "/api/trips/plan",
        headers=h,
        json={"origin": "London", "destination": "Paris", "start_date": _future(2), "end_date": _future(4), "budget": 1000},
    ).json()
    tid = trip["id"]

    # 1. Activity validation (reject negative cost or short title)
    bad_act = client.post(
        f"/api/trips/{tid}/items",
        headers=h,
        json={"day_number": 1, "time_slot": "Morning", "title": "A", "location_name": "Paris", "estimated_cost": -5},
    )
    assert bad_act.status_code == 422

    # 2. Add custom activity
    add_res = client.post(
        f"/api/trips/{tid}/items",
        headers=h,
        json={"day_number": 1, "time_slot": "Afternoon", "title": "Louvre Visit", "location_name": "Louvre Museum", "estimated_cost": 45.0},
    )
    assert add_res.status_code == 201
    item_id = add_res.json()["id"]

    # 3. Edit custom activity
    patch_res = client.patch(
        f"/api/trips/{tid}/items/{item_id}",
        headers=h,
        json={"title": "Louvre Evening Tour", "estimated_cost": 60.0},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "Louvre Evening Tour"
    assert patch_res.json()["estimated_cost"] == 60.0

    # 4. Delete custom activity
    del_res = client.delete(f"/api/trips/{tid}/items/{item_id}", headers=h)
    assert del_res.status_code == 204

    # 5. Simulate legacy trip with 0 packing items -> regenerate weather-aware checklist
    db_session.query(PackingItem).filter(PackingItem.trip_id == tid).delete()
    db_session.commit()
    gen_res = client.post(f"/api/trips/{tid}/packing/generate", headers=h)
    assert gen_res.status_code == 200
    items = gen_res.json()
    names = " ".join(i["item_name"].lower() for i in items)
    assert "umbrella" in names  # rain alert
    assert "warm jacket" in names  # temp_min <= 12


@pytest.mark.asyncio
async def test_hotel_date_validation():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    res = await search_hotels("Paris", checkin=yesterday, checkout=_future(2))
    assert res["source"] == "validation_error"
    assert "past" in res["notice"].lower()

    res2 = await search_hotels("Paris", checkin=_future(5), checkout=_future(3))
    assert res2["source"] == "validation_error"
    assert "after check-in" in res2["notice"].lower()


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_phase1_nearby_essentials_and_hotels():
    for cat in ("restaurant", "hospital", "pharmacy", "atm"):
        res = await search_nearby_places("Paris", cat)
        assert len(res["places"]) > 0, f"Expected live results for {cat}"
        assert res["places"][0]["distance_km"] >= 0

    hotels = await search_hotels("Paris", checkin=_future(3), checkout=_future(5), guests=2, rooms=1)
    assert len(hotels["hotels"]) > 0
    assert hotels["hotels"][0]["price_display"] == "Check price on provider"
