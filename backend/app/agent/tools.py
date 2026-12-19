import json
from langchain_core.tools import tool
from app.services.weather import fetch_weather
from app.services.travel_apis import compare_travel_options
from app.services.maps import compute_route


@tool
async def weather_tool(city: str, start_date: str | None = None, end_date: str | None = None) -> str:
    """Get live weather forecast and rain advisories within Open-Meteo's supported 16-day window."""
    data = await fetch_weather(city, start_date=start_date, end_date=end_date)
    return json.dumps(data)


@tool
async def travel_compare_tool(
    origin: str,
    destination: str,
    depart_date: str,
    return_date: str,
    budget: float = 1500.0,
    currency: str = "USD",
) -> str:
    """Compare available flight, train, bus, and road options with real routing and provider redirect URLs."""
    data = await compare_travel_options(
        origin, destination, depart_date, return_date, currency=currency, max_price=budget
    )
    return json.dumps(data)


@tool
async def route_distance_tool(origin: str, destination: str) -> str:
    """Compute actual road distance and estimated travel time between origin and destination."""
    data = await compute_route(origin, destination)
    return json.dumps(data)


TRAVEL_TOOLS = [weather_tool, travel_compare_tool, route_distance_tool]
