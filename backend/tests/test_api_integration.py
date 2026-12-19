from datetime import date, timedelta
import pymupdf


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _register_and_headers(client, email: str, name: str = "Test User") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "Password123!"},
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_full_trip_booking_budget_and_document_flow(client, monkeypatch):
    # Mock external network calls in unit/integration test so it runs fast & deterministically offline
    async def fake_weather(city, start_date=None, end_date=None):
        return {
            "city": city,
            "data_label": "mocked",
            "source": "Open-Meteo",
            "last_updated": "2026-12-15T00:00:00Z",
            "latitude": 48.8566,
            "longitude": 2.3522,
            "daily": [{"date": _future(2), "temp_max_c": 22.0, "temp_min_c": 14.0, "condition": "Clear", "is_rain_alert": False}],
            "advisory": "Dry forecast.",
        }

    async def fake_resolve(place):
        return {"name": place, "latitude": 48.8566, "longitude": 2.3522, "is_verified": True, "source": "mock"}

    async def fake_route(origin, destination):
        return {
            "origin": origin,
            "destination": destination,
            "origin_coords": {"lat": 51.5074, "lng": -0.1278},
            "destination_coords": {"lat": 48.8566, "lng": 2.3522},
            "distance_km": 450.0,
            "duration_minutes": 320,
            "duration_text": "5h 20m",
            "geometry": [[51.5074, -0.1278], [48.8566, 2.3522]],
            "source": "mock_osrm",
            "last_updated": "2026-12-15T00:00:00Z",
        }

    async def fake_places(dest):
        return {
            "destination": dest,
            "source": "openstreetmap_overpass",
            "places": [
                {"name": "Louvre Museum", "category": "sightseeing", "description": "Art museum", "address": "Paris", "latitude": 48.8606, "longitude": 2.3376, "opening_hours": "09:00-18:00", "estimated_duration_mins": 90, "best_time": "Morning", "is_indoor": True, "provider_id": "osm:way/10", "source": "openstreetmap_overpass"},
                {"name": "Jardin des Tuileries", "category": "activity", "description": "Public garden", "address": "Paris", "latitude": 48.8635, "longitude": 2.3275, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Afternoon", "is_indoor": False, "provider_id": "osm:way/11", "source": "openstreetmap_overpass"},
                {"name": "Le Bouillon Chartier", "category": "food", "description": "Historic brasserie", "address": "Paris", "latitude": 48.8718, "longitude": 2.3431, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Evening", "is_indoor": True, "provider_id": "osm:node/12", "source": "openstreetmap_overpass"},
            ],
        }

    monkeypatch.setattr("app.services.weather.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.tools.fetch_weather", fake_weather)
    monkeypatch.setattr("app.services.maps.resolve_place", fake_resolve)
    monkeypatch.setattr("app.agent.graph.fetch_real_places", fake_places)
    monkeypatch.setattr("app.services.maps.compute_route", fake_route)
    monkeypatch.setattr("app.agent.tools.compute_route", fake_route)
    monkeypatch.setattr("app.services.travel_apis.compute_route", fake_route)

    headers = _register_and_headers(client, "flow@example.com", "Flow User")

    trip_res = client.post(
        "/api/trips/plan",
        headers=headers,
        json={
            "origin": "London",
            "destination": "Paris",
            "start_date": _future(2),
            "end_date": _future(4),
            "budget": 1200,
            "currency": "USD",
            "interests": ["culture", "food"],
        },
    )
    assert trip_res.status_code == 201
    trip = trip_res.json()
    trip_id = trip["id"]
    assert len(trip["itinerary_items"]) >= 3
    assert len(trip["packing_items"]) >= 5

    # Replan due to weather change
    replan_res = client.post(
        f"/api/trips/{trip_id}/replan",
        headers=headers,
        json={"reason": "weather_change", "details": "Heavy rain expected"},
    )
    assert replan_res.status_code == 200
    assert "weather_change" in replan_res.json()["summary"]

    # Group member & shared expense + settlement
    m_res = client.post(
        f"/api/trips/{trip_id}/members",
        headers=headers,
        json={"name": "Sam", "share_weight": 1.0},
    )
    assert m_res.status_code == 201
    e_res = client.post(
        f"/api/trips/{trip_id}/expenses",
        headers=headers,
        json={
            "title": "Museum Passes",
            "category": "tickets",
            "amount": 60.0,
            "paid_by": "Flow User",
            "split_among": ["Flow User", "Sam"],
        },
    )
    assert e_res.status_code == 201
    b_res = client.get(f"/api/trips/{trip_id}/budget", headers=headers)
    assert b_res.status_code == 200
    assert b_res.json()["actual_spent"] == 60.0
    assert b_res.json()["settlements"][0]["from"] == "Sam"
    assert b_res.json()["settlements"][0]["amount"] == 30.0

    # HITL booking request + approval
    req_res = client.post(
        "/api/bookings/request",
        headers=headers,
        json={
            "trip_id": trip_id,
            "booking_type": "hotel",
            "provider": "Verified Hotel",
            "title": "Paris Center Hotel",
            "price": 150.0,
            "currency": "USD",
            "data_label": "estimated",
        },
    )
    assert req_res.status_code == 201
    booking = req_res.json()
    app_res = client.post(
        f"/api/bookings/{booking['id']}/approve",
        headers=headers,
        json={"approved": True, "confirmation_note": "Looks good"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "confirmed_sandbox"

    # Budget now reflects confirmed sandbox booking ($150) + expense ($60) = $210 committed
    b2_res = client.get(f"/api/trips/{trip_id}/budget", headers=headers)
    assert b2_res.status_code == 200
    assert b2_res.json()["confirmed_bookings_cost"] == 150.0
    assert b2_res.json()["total_committed"] == 210.0
    assert b2_res.json()["remaining_budget"] == 990.0

    # PDF Extraction
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "HOTEL RESERVATION\nBooking Ref: HTL5544\nGuest: Flow User\nTotal: USD 150.00")
    pdf_bytes = doc.tobytes()
    doc.close()

    doc_res = client.post(
        "/api/documents/extract",
        headers=headers,
        files={"file": ("hotel.pdf", pdf_bytes, "application/pdf")},
    )
    assert doc_res.status_code == 201
    assert doc_res.json()["confirmation_code"] == "HTL5544"

    # Downloadable PDF Itinerary
    pdf_dl = client.get(f"/api/trips/{trip_id}/pdf", headers=headers)
    assert pdf_dl.status_code == 200
    assert pdf_dl.headers["content-type"] == "application/pdf"
