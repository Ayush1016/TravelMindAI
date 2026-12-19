"""Lightweight MCP Server exposing reusable TravelMind AI tools."""
from mcp.server.mcpserver import MCPServer
from app.services.weather import fetch_weather
from app.services.travel_apis import compare_travel_options
from app.services.maps import compute_route
from app.services.budget import calculate_budget_summary


mcp = MCPServer("TravelMindMCP")


@mcp.tool()
async def get_weather_forecast(city: str) -> dict:
    """Fetch 7-day weather forecast from Open-Meteo for a destination city."""
    return await fetch_weather(city)


@mcp.tool()
async def compare_travel_options_tool(
    origin: str,
    destination: str,
    depart_date: str,
    return_date: str,
    budget: float,
    currency: str = "USD",
) -> dict:
    """Compare flight, train, bus, and road options using verified routing and provider links."""
    return await compare_travel_options(
        origin, destination, depart_date, return_date, currency=currency, max_price=budget
    )


@mcp.tool()
async def compute_route_distance(origin: str, destination: str) -> dict:
    """Compute distance and estimated travel time between two locations."""
    return await compute_route(origin, destination)


@mcp.tool()
def optimize_trip_budget(total_budget: float, item_costs: list[float]) -> dict:
    """Calculate budget utilization and optimization recommendations."""
    return calculate_budget_summary(total_budget, item_costs, [], [])


if __name__ == "__main__":
    mcp.run()
