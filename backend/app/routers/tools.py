from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from app.auth import get_current_user
from app.models import User
from app.services.hotels import search_hotels
from app.services.maps import (
    autocomplete_places,
    check_streetview_availability,
    compute_itinerary_route,
    compute_route,
    search_nearby_places,
)
from app.services.travel_apis import compare_travel_options
from app.services.weather import fetch_weather


router = APIRouter(prefix="/api/tools", tags=["tools"])


class WaypointsRequest(BaseModel):
    waypoints: list[list[float]] = Field(default_factory=list, max_length=30)


@router.get("/autocomplete")
async def get_autocomplete(
    q: str = Query(..., min_length=2, max_length=120),
    _: User = Depends(get_current_user),
):
    return await autocomplete_places(q)


@router.get("/weather")
async def get_weather(
    city: str = Query(..., min_length=2, max_length=120),
    start_date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end_date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    _: User = Depends(get_current_user),
):
    return await fetch_weather(city, start_date=start_date, end_date=end_date)


@router.get("/compare")
async def get_comparison(
    origin: str = Query(..., min_length=2, max_length=120),
    destination: str = Query(..., min_length=2, max_length=120),
    depart_date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$"),
    return_date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$"),
    currency: str = Query("USD", min_length=3, max_length=10),
    mode: str | None = Query(None),
    max_price: float | None = Query(None, gt=0),
    max_duration_minutes: int | None = Query(None, gt=0),
    departure_window: str | None = Query(None),
    _: User = Depends(get_current_user),
):
    return await compare_travel_options(
        origin,
        destination,
        depart_date,
        return_date,
        currency=currency,
        mode_filter=mode,
        max_price=max_price,
        max_duration_minutes=max_duration_minutes,
        departure_window=departure_window,
    )


@router.get("/hotels")
async def get_hotels(
    destination: str = Query(..., min_length=2, max_length=120),
    checkin: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    checkout: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    guests: int = Query(2, ge=1, le=20),
    rooms: int = Query(1, ge=1, le=10),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, gt=0),
    min_rating: float | None = Query(None, ge=0, le=5),
    category: str | None = Query(None),
    amenities: str = Query(""),
    max_distance_km: float | None = Query(None, gt=0),
    sort_by: str = Query("distance"),
    _: User = Depends(get_current_user),
):
    amenity_list = [a.strip() for a in amenities.split(",") if a.strip()]
    return await search_hotels(
        destination=destination,
        checkin=checkin,
        checkout=checkout,
        guests=guests,
        rooms=rooms,
        min_price=min_price,
        max_price=max_price,
        min_rating=min_rating,
        category=category,
        amenities=amenity_list,
        max_distance_km=max_distance_km,
        sort_by=sort_by,
    )


@router.get("/nearby")
async def get_nearby(
    city: str = Query(..., min_length=2, max_length=120),
    category: str = Query("restaurant"),
    radius_m: int = Query(3000, ge=200, le=15000),
    _: User = Depends(get_current_user),
):
    return await search_nearby_places(city, category=category, radius_m=radius_m)


@router.get("/route")
async def get_route(
    origin: str = Query(..., min_length=2, max_length=120),
    destination: str = Query(..., min_length=2, max_length=120),
    _: User = Depends(get_current_user),
):
    return await compute_route(origin, destination)


@router.post("/itinerary-route")
async def post_itinerary_route(
    payload: WaypointsRequest,
    _: User = Depends(get_current_user),
):
    pts = [(float(w[0]), float(w[1])) for w in payload.waypoints if len(w) >= 2]
    return await compute_itinerary_route(pts)


@router.get("/streetview-check")
async def get_streetview_check(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    _: User = Depends(get_current_user),
):
    return await check_streetview_availability(lat, lng)
