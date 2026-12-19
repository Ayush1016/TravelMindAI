from datetime import date, timedelta
import pytest
from app.agent.graph import travel_graph
from app.mcp_server import mcp


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


@pytest.mark.asyncio
async def test_langgraph_workflow_and_tool_calling(monkeypatch):
    async def fake_weather(city, start_date=None, end_date=None):
        return {"city": city, "data_label": "mocked", "source": "Open-Meteo", "last_updated": "now", "daily": [{"date": _future(2), "is_rain_alert": False}], "advisory": "ok"}

    async def fake_route(o, d):
        return {"origin": o, "destination": d, "distance_km": 1400, "duration_text": "16h", "source": "mock", "last_updated": "now"}

    async def fake_places(dest):
        return {
            "destination": dest,
            "source": "openstreetmap_overpass",
            "places": [
                {"name": "Colosseum", "category": "sightseeing", "description": "Ancient amphitheatre", "address": "Piazza del Colosseo, Rome", "latitude": 41.8902, "longitude": 12.4922, "opening_hours": "09:00-19:00", "estimated_duration_mins": 90, "best_time": "Morning", "is_indoor": False, "provider_id": "osm:way/1", "source": "openstreetmap_overpass"},
                {"name": "Villa Borghese", "category": "activity", "description": "Landscape garden", "address": "Rome", "latitude": 41.9142, "longitude": 12.4922, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Afternoon", "is_indoor": False, "provider_id": "osm:way/2", "source": "openstreetmap_overpass"},
                {"name": "Trattoria da Enzo", "category": "food", "description": "Roman cuisine", "address": "Via dei Vascellari, Rome", "latitude": 41.8876, "longitude": 12.4776, "opening_hours": "12:00-23:00", "estimated_duration_mins": 60, "best_time": "Evening", "is_indoor": True, "provider_id": "osm:node/3", "source": "openstreetmap_overpass"},
            ],
        }

    monkeypatch.setattr("app.agent.tools.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.tools.compute_route", fake_route)
    monkeypatch.setattr("app.agent.graph.fetch_real_places", fake_places)

    result = await travel_graph.ainvoke(
        {
            "origin": "London",
            "destination": "Rome",
            "start_date": _future(2),
            "end_date": _future(3),
            "budget": 1500.0,
            "currency": "USD",
            "interests": ["history", "food"],
        }
    )
    assert result["tool_calls_log"] == ["weather_tool", "route_distance_tool", "places_discovery"]
    items = result["plan"]["items"]
    assert len(items) == 3
    assert {i["title"] for i in items} == {"Colosseum", "Villa Borghese", "Trattoria da Enzo"}
    assert all(i["provider_id"] and i["source"] == "openstreetmap_overpass" for i in items)
    assert all(i.get("latitude") is not None and item.get("longitude") is not None for i in items for item in [i])


@pytest.mark.asyncio
async def test_mcp_server_exposes_expected_tools():
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert {
        "get_weather_forecast",
        "compare_travel_options_tool",
        "compute_route_distance",
        "optimize_trip_budget",
    }.issubset(tool_names)
