from datetime import date, timedelta


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_ai_copilot_create_and_inplace_refinements(client, monkeypatch):
    async def fake_weather(city, start_date=None, end_date=None):
        return {"city": city, "data_label": "mocked", "source": "Open-Meteo", "last_updated": "now", "daily": [], "advisory": "Clear"}

    async def fake_route(o, d):
        return {"origin": o, "destination": d, "distance_km": 450, "duration_text": "5h", "source": "mock", "last_updated": "now"}

    async def fake_places(dest):
        return {
            "destination": dest,
            "source": "openstreetmap_overpass",
            "places": [
                {"name": "Louvre Museum", "category": "sightseeing", "description": "Art museum", "address": "Paris", "latitude": 48.8606, "longitude": 2.3376, "opening_hours": "", "estimated_duration_mins": 90, "best_time": "Morning", "is_indoor": True, "provider_id": "osm:1", "source": "openstreetmap_overpass"},
                {"name": "Jardin du Luxembourg", "category": "activity", "description": "Park", "address": "Paris", "latitude": 48.8462, "longitude": 2.3372, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Afternoon", "is_indoor": False, "provider_id": "osm:2", "source": "openstreetmap_overpass"},
                {"name": "Bistro Paul Bert", "category": "food", "description": "Bistro", "address": "Paris", "latitude": 48.8522, "longitude": 2.3853, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Evening", "is_indoor": True, "provider_id": "osm:3", "source": "openstreetmap_overpass"},
                {"name": "Eiffel Tower", "category": "sightseeing", "description": "Tower", "address": "Paris", "latitude": 48.8584, "longitude": 2.2945, "opening_hours": "", "estimated_duration_mins": 90, "best_time": "Morning", "is_indoor": False, "provider_id": "osm:4", "source": "openstreetmap_overpass"},
                {"name": "Parc Monceau", "category": "activity", "description": "Park", "address": "Paris", "latitude": 48.8796, "longitude": 2.3089, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Afternoon", "is_indoor": False, "provider_id": "osm:5", "source": "openstreetmap_overpass"},
                {"name": "Chez Janou", "category": "food", "description": "Provencal restaurant", "address": "Paris", "latitude": 48.8565, "longitude": 2.3672, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Evening", "is_indoor": True, "provider_id": "osm:6", "source": "openstreetmap_overpass"},
                {"name": "Septime", "category": "food", "description": "Modern French", "address": "Paris", "latitude": 48.8537, "longitude": 2.3806, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Evening", "is_indoor": True, "provider_id": "osm:7", "source": "openstreetmap_overpass"},
            ],
        }

    monkeypatch.setattr("app.agent.tools.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.tools.compute_route", fake_route)
    monkeypatch.setattr("app.agent.graph.fetch_real_places", fake_places)
    monkeypatch.setattr("app.routers.trips.fetch_real_places", fake_places)

    reg = client.post(
        "/api/auth/register",
        json={"email": "copilot@example.com", "full_name": "Copilot User", "password": "Password123!"},
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}

    # 1. Create trip via Copilot
    c1 = client.post(
        "/api/trips/copilot",
        headers=h,
        json={
            "message": "Plan a 2-day trip to Paris",
            "origin": "London",
            "destination": "Paris",
            "start_date": _future(2),
            "end_date": _future(3),
            "budget": 1000,
            "currency": "USD",
            "travelers": 2,
        },
    )
    assert c1.status_code == 200
    trip_id = c1.json()["trip"]["id"]

    # 2. Reduce budget in-place (must not create duplicate trip)
    c2 = client.post(
        "/api/trips/copilot",
        headers=h,
        json={"message": "Reduce my trip budget", "trip_id": trip_id},
    )
    assert c2.status_code == 200
    assert c2.json()["trip"]["id"] == trip_id
    assert c2.json()["trip"]["budget"] == 850.0

    # 3. Make Day 2 less busy
    c3 = client.post(
        "/api/trips/copilot",
        headers=h,
        json={"message": "Make Day 2 less busy", "trip_id": trip_id},
    )
    assert c3.status_code == 200
    day2_items = [i for i in c3.json()["trip"]["itinerary_items"] if i["day_number"] == 2]
    assert len(day2_items) <= 2

    # 4. Replace restaurant with real unused restaurant
    c4 = client.post(
        "/api/trips/copilot",
        headers=h,
        json={"message": "Replace this restaurant", "trip_id": trip_id},
    )
    assert c4.status_code == 200
    assert "Replaced '" in c4.json()["reply"]
    assert "Chez Janou" in c4.json()["reply"] or "Septime" in c4.json()["reply"]

    # Confirm still only 1 trip exists
    trips = client.get("/api/trips", headers=h).json()
    assert len(trips) == 1
