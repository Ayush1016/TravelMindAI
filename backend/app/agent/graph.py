import asyncio
import json
import re
from datetime import datetime
from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, ValidationError

from app.agent.llm import get_openrouter_llm
from app.agent.tools import route_distance_tool, weather_tool
from app.config import get_settings
from app.services.maps import haversine_km
from app.services.places import fetch_real_places


class TravelAgentState(TypedDict, total=False):
    origin: str
    destination: str
    start_date: str
    end_date: str
    budget: float
    currency: str
    interests: list[str]
    replan_reason: str
    replan_details: str
    day_number: int | None
    weather_data: dict[str, Any]
    route_data: dict[str, Any]
    places_data: dict[str, Any]
    plan: dict[str, Any]
    data_source: str
    model_used: str
    tool_calls_log: list[str]


class LLMSelectedSlot(BaseModel):
    day_number: int = Field(ge=1, le=30)
    time_slot: str
    place_index: int = Field(ge=0)
    why_visit: str = Field(default="", max_length=300)
    estimated_cost: float = Field(ge=0.0, le=50000.0)


class LLMSelectionPlan(BaseModel):
    summary: str = Field(min_length=10, max_length=1000)
    selections: list[LLMSelectedSlot] = Field(min_length=1, max_length=40)


def _trip_days(start_date: str, end_date: str) -> int:
    try:
        d1 = datetime.strptime(start_date, "%Y-%m-%d")
        d2 = datetime.strptime(end_date, "%Y-%m-%d")
        return max(1, min((d2 - d1).days + 1, 14))
    except ValueError:
        return 3


async def gather_context_node(state: TravelAgentState) -> TravelAgentState:
    """Fetch live weather, route, and real destination places concurrently."""
    weather_raw, route_raw, places_res = await asyncio.gather(
        weather_tool.ainvoke(
            {
                "city": state["destination"],
                "start_date": state.get("start_date"),
                "end_date": state.get("end_date"),
            }
        ),
        route_distance_tool.ainvoke(
            {"origin": state["origin"], "destination": state["destination"]}
        ),
        fetch_real_places(state["destination"]),
    )

    return {
        "weather_data": json.loads(weather_raw),
        "route_data": json.loads(route_raw),
        "places_data": places_res,
        "tool_calls_log": ["weather_tool", "route_distance_tool", "places_discovery"],
    }


def _place_to_item(
    place: dict[str, Any],
    day_number: int,
    time_slot: str,
    est_cost: float,
    why_visit: str = "",
    travel_mins: int | None = None,
) -> dict[str, Any]:
    return {
        "day_number": day_number,
        "time_slot": time_slot,
        "title": place["name"],
        "category": place.get("category", "sightseeing"),
        "location_name": place["name"],
        "address": place.get("address", ""),
        "description": why_visit or place.get("description", ""),
        "opening_hours": place.get("opening_hours", ""),
        "estimated_duration_mins": int(place.get("estimated_duration_mins", 60)),
        "best_time": place.get("best_time", time_slot),
        "travel_time_mins": travel_mins,
        "provider_id": place.get("provider_id", ""),
        "source": place.get("source", ""),
        "latitude": place.get("latitude"),
        "longitude": place.get("longitude"),
        "is_verified_location": bool(place.get("latitude") is not None and place.get("longitude") is not None),
        "estimated_cost": round(est_cost, 2),
        "notes": f"Source: {place.get('source', 'provider')} (cost is an estimate)",
        "is_indoor": bool(place.get("is_indoor", False)),
    }


def _order_geographically(places: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(places) <= 2:
        return places
    remaining = list(places)
    ordered = [remaining.pop(0)]
    while remaining:
        last = ordered[-1]
        nearest_idx = min(
            range(len(remaining)),
            key=lambda i: haversine_km(
                last["latitude"], last["longitude"], remaining[i]["latitude"], remaining[i]["longitude"]
            ),
        )
        ordered.append(remaining.pop(nearest_idx))
    return ordered


def _build_grounded_plan(state: TravelAgentState) -> dict[str, Any]:
    places = state.get("places_data", {}).get("places", [])
    dest = state["destination"]
    days = _trip_days(state["start_date"], state["end_date"])
    budget = float(state["budget"])
    weather = state.get("weather_data", {})
    replan_reason = state.get("replan_reason", "")
    target_day = state.get("day_number")

    if not places:
        return {
            "summary": f"Real place data is currently unavailable for {dest}. No fabricated venues were generated.",
            "items": [],
            "budget_notes": "Add a Google Places API key or retry when OpenStreetMap is reachable.",
        }

    # Separate by category so each day balances sightseeing, activities, and food without repeating venues
    sights = [p for p in places if p["category"] == "sightseeing"]
    acts = [p for p in places if p["category"] == "activity"]
    foods = [p for p in places if p["category"] == "food"]
    used_names: set[str] = set()

    def pop_unused(pool: list[dict[str, Any]], fallback_pools: list[list[dict[str, Any]]]) -> dict[str, Any] | None:
        for src in [pool, *fallback_pools]:
            for item in src:
                if item["name"].lower() not in used_names:
                    used_names.add(item["name"].lower())
                    return item
        return None

    day_range = [target_day] if target_day else list(range(1, days + 1))
    per_item_cost = round(min((budget * 0.35) / max(1, len(day_range) * 3), 25.0), 2)
    items: list[dict[str, Any]] = []

    for day in day_range:
        day_picks: list[tuple[str, dict[str, Any]]] = []
        p1 = pop_unused(sights, [acts, foods])
        if p1:
            day_picks.append(("Morning", p1))
        p2 = pop_unused(acts, [sights, foods])
        if p2:
            day_picks.append(("Afternoon", p2))
        p3 = pop_unused(foods, [acts, sights])
        if p3:
            day_picks.append(("Evening", p3))

        # Order stops geographically within the day to minimize travel
        ordered_places = _order_geographically([p for _, p in day_picks])
        slots = [s for s, _ in day_picks]
        prev_place = None
        for idx, (slot, pl) in enumerate(zip(slots, ordered_places)):
            travel_mins = None
            if prev_place is not None:
                dist = haversine_km(
                    prev_place["latitude"], prev_place["longitude"], pl["latitude"], pl["longitude"]
                )
                travel_mins = max(5, round((dist / 22.0) * 60))
            cost = 0.0 if pl["category"] == "activity" and "park" in pl["name"].lower() else per_item_cost
            items.append(_place_to_item(pl, day, slot, cost, travel_mins=travel_mins))
            prev_place = pl

    prefix = f"[Replanned: {replan_reason}] " if replan_reason else ""
    summary = (
        f"{prefix}{days}-day {dest} itinerary from {state['origin']} using {len(items)} real places "
        f"({state.get('places_data', {}).get('source', 'provider')}). Weather: {weather.get('advisory', 'Check forecast')}."
    )
    return {
        "summary": summary[:980],
        "items": items,
        "budget_notes": "All venues come from real map/place providers; activity costs are estimates.",
    }


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    return json.loads(cleaned)


async def plan_itinerary_node(state: TravelAgentState) -> TravelAgentState:
    """LLM selects and explains ONLY from real provider-returned places (never invents venues)."""
    places = state.get("places_data", {}).get("places", [])
    if not places:
        return {
            "plan": _build_grounded_plan(state),
            "data_source": "unavailable",
            "model_used": "none",
        }

    settings = get_settings()
    if settings.is_ai_demo_mode:
        return {
            "plan": _build_grounded_plan(state),
            "data_source": "real_places_grounded",
            "model_used": "deterministic_geo_planner",
        }

    days = _trip_days(state["start_date"], state["end_date"])
    catalog = [
        {
            "index": i,
            "name": p["name"],
            "category": p["category"],
            "opening_hours": p.get("opening_hours", ""),
            "duration_mins": p.get("estimated_duration_mins", 60),
        }
        for i, p in enumerate(places[:20])
    ]
    prompt = (
        "Select real places by their index from the catalog below to build a balanced itinerary. "
        "NEVER invent new places or repeat the same index. Return ONLY JSON: "
        '{"summary": str, "selections": [{"day_number": int, "time_slot": "Morning"|"Afternoon"|"Evening", '
        '"place_index": int, "why_visit": str, "estimated_cost": number}]}.\n'
        f"Trip: {state['origin']} -> {state['destination']}, {days} days, Budget: {state['budget']} {state.get('currency', 'USD')}, "
        f"Interests: {', '.join(state.get('interests') or ['culture', 'food'])}.\n"
        f"Weather: {state.get('weather_data', {}).get('advisory', '')}.\n"
        f"Catalog: {json.dumps(catalog)}"
    )

    for model_id in settings.fallback_model_list[:1]:
        llm = get_openrouter_llm(model_name=model_id)
        if llm is None:
            break
        try:
            resp = await asyncio.wait_for(llm.ainvoke(prompt), timeout=12.0)
            raw_text = resp.content if isinstance(resp.content, str) else str(resp.content)
            parsed = LLMSelectionPlan.model_validate(_extract_json_object(raw_text))

            used_idx: set[int] = set()
            items: list[dict[str, Any]] = []
            prev_by_day: dict[int, dict[str, Any]] = {}
            for sel in parsed.selections:
                if sel.place_index >= len(places) or sel.place_index in used_idx:
                    continue
                used_idx.add(sel.place_index)
                pl = places[sel.place_index]
                prev = prev_by_day.get(sel.day_number)
                travel_mins = None
                if prev is not None:
                    dist = haversine_km(prev["latitude"], prev["longitude"], pl["latitude"], pl["longitude"])
                    travel_mins = max(5, round((dist / 22.0) * 60))
                items.append(
                    _place_to_item(
                        pl,
                        sel.day_number,
                        sel.time_slot,
                        sel.estimated_cost,
                        why_visit=sel.why_visit,
                        travel_mins=travel_mins,
                    )
                )
                prev_by_day[sel.day_number] = pl

            if items:
                return {
                    "plan": {
                        "summary": parsed.summary,
                        "items": items,
                        "budget_notes": "Real places selected by AI; costs are estimates.",
                    },
                    "data_source": "openrouter_live_grounded",
                    "model_used": model_id,
                }
        except (ValidationError, json.JSONDecodeError, Exception):
            continue

    return {
        "plan": _build_grounded_plan(state),
        "data_source": "real_places_grounded",
        "model_used": "deterministic_geo_planner",
    }


async def finalize_order_node(state: TravelAgentState) -> TravelAgentState:
    plan = state.get("plan", {})
    for idx, item in enumerate(plan.get("items", [])):
        item["sort_order"] = idx
    return {"plan": plan}


def build_travel_graph():
    builder = StateGraph(TravelAgentState)
    builder.add_node("gather_context", gather_context_node)
    builder.add_node("plan_itinerary", plan_itinerary_node)
    builder.add_node("finalize_order", finalize_order_node)

    builder.add_edge(START, "gather_context")
    builder.add_edge("gather_context", "plan_itinerary")
    builder.add_edge("plan_itinerary", "finalize_order")
    builder.add_edge("finalize_order", END)
    return builder.compile()


travel_graph = build_travel_graph()
