from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import quote_plus
import httpx
from app.config import get_settings
from app.services.maps import NOMINATIM_URL, OVERPASS_URL, USER_AGENT, haversine_km, resolve_place


async def _search_duffel_stays(
    lat: float,
    lng: float,
    checkin: str,
    checkout: str,
    guests: int,
    rooms: int,
    token: str,
    booking_redirect: str,
) -> list[dict[str, Any]]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Duffel-Version": "v2",
        "Content-Type": "application/json",
    }
    payload = {
        "data": {
            "location": {
                "geographic_coordinates": {"latitude": lat, "longitude": lng},
                "radius": 10,
            },
            "check_in_date": checkin,
            "check_out_date": checkout,
            "adults": guests,
            "rooms": rooms,
        }
    }
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post("https://api.duffel.com/stays/search", headers=headers, json=payload)
        resp.raise_for_status()
        results = resp.json().get("data", {}).get("results", [])[:15]
        hotels = []
        for r in results:
            acc = r.get("accommodation", {})
            loc = acc.get("location", {}).get("geographic_coordinates", {})
            hlat, hlng = loc.get("latitude"), loc.get("longitude")
            cheapest = r.get("cheapest_rate_total_amount")
            curr = r.get("cheapest_rate_currency", "USD")
            price_val = float(cheapest) if cheapest is not None else None
            hotels.append(
                {
                    "name": acc.get("name", "Duffel Stays Property"),
                    "address": acc.get("location", {}).get("address", {}).get("line_one", ""),
                    "phone": acc.get("phone_number") or "",
                    "rating": acc.get("rating"),
                    "reviews_count": acc.get("review_score"),
                    "photo_url": (acc.get("photos") or [{}])[0].get("url", ""),
                    "latitude": hlat,
                    "longitude": hlng,
                    "website": "",
                    "category": "hotel",
                    "amenities": [a.get("type", "").lower() for a in acc.get("amenities", []) if a.get("type")],
                    "distance_km": (
                        haversine_km(lat, lng, float(hlat), float(hlng))
                        if hlat is not None and hlng is not None
                        else None
                    ),
                    "price": price_val,
                    "price_display": f"{curr} {price_val:.2f} (Sandbox)" if price_val is not None else "Check price on provider",
                    "currency": curr,
                    "data_label": "duffel_stays_sandbox",
                    "external_redirect_url": booking_redirect,
                }
            )
        return hotels


async def search_hotels(
    destination: str,
    checkin: str | None = None,
    checkout: str | None = None,
    guests: int = 2,
    rooms: int = 1,
    min_price: float | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    category: str | None = None,
    amenities: list[str] | None = None,
    max_distance_km: float | None = None,
    sort_by: str = "distance",
) -> dict[str, Any]:
    """Search real hotels via Duffel Stays (if configured), Google Places, or OpenStreetMap. Never fabricates hotels or prices."""
    now_iso = datetime.now(timezone.utc).isoformat()
    settings = get_settings()

    if checkin and checkout:
        try:
            ci = date.fromisoformat(checkin)
            co = date.fromisoformat(checkout)
            if ci < date.today():
                return {
                    "destination": destination,
                    "source": "validation_error",
                    "last_updated": now_iso,
                    "hotels": [],
                    "notice": "Check-in date cannot be in the past.",
                }
            if co <= ci:
                return {
                    "destination": destination,
                    "source": "validation_error",
                    "last_updated": now_iso,
                    "hotels": [],
                    "notice": "Check-out date must be after check-in date.",
                }
        except ValueError:
            pass

    geo = await resolve_place(destination)
    if not geo["is_verified"] or geo["latitude"] is None or geo["longitude"] is None:
        return {
            "destination": destination,
            "source": "unavailable",
            "last_updated": now_iso,
            "hotels": [],
            "notice": "Could not geocode destination for real hotel discovery.",
        }

    lat0, lon0 = float(geo["latitude"]), float(geo["longitude"])
    booking_redirect = (
        f"https://www.booking.com/searchresults.html?ss={quote_plus(destination)}"
        + (f"&checkin={checkin}&checkout={checkout}" if checkin and checkout else "")
        + f"&group_adults={guests}&no_rooms={rooms}"
    )

    hotels: list[dict[str, Any]] = []
    source_used = "openstreetmap_overpass"

    # 1. Duffel Stays API (date-specific room pricing in sandbox)
    if not settings.is_duffel_demo_mode and checkin and checkout:
        try:
            hotels = await _search_duffel_stays(
                lat0, lon0, checkin, checkout, guests, rooms, settings.duffel_api_token, booking_redirect
            )
            if hotels:
                source_used = "duffel_stays_sandbox"
        except Exception:
            hotels = []

    # 2. Google Places API if key is configured
    if not hotels and settings.google_maps_api_key.strip():
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://maps.googleapis.com/maps/api/place/textsearch/json",
                    params={
                        "query": f"hotels in {destination}",
                        "type": "lodging",
                        "key": settings.google_maps_api_key.strip(),
                    },
                )
                resp.raise_for_status()
                results = resp.json().get("results") or []
                for r in results[:15]:
                    loc = r.get("geometry", {}).get("location", {})
                    lat, lng = loc.get("lat"), loc.get("lng")
                    dist = (
                        haversine_km(lat0, lon0, float(lat), float(lng))
                        if lat is not None and lng is not None
                        else None
                    )
                    hotels.append(
                        {
                            "name": r.get("name"),
                            "address": r.get("formatted_address", destination),
                            "phone": "",
                            "rating": r.get("rating"),
                            "reviews_count": r.get("user_ratings_total"),
                            "photo_url": "",
                            "latitude": lat,
                            "longitude": lng,
                            "website": "",
                            "category": "hotel",
                            "amenities": [],
                            "distance_km": dist,
                            "price": None,
                            "price_display": "Check price on provider",
                            "currency": "USD",
                            "data_label": "google_places_live",
                            "external_redirect_url": booking_redirect,
                        }
                    )
                if hotels:
                    source_used = "google_places"
        except Exception:
            hotels = []

    # 3. Overpass API (primary + mirror)
    if not hotels:
        query = f"""
        [out:json][timeout:9];
        (
          nwr["tourism"~"hotel|guest_house|hostel|motel"](around:6000,{lat0},{lon0});
        );
        out center 25;
        """
        for endpoint in (OVERPASS_URL, "https://overpass.kumi.systems/api/interpreter"):
            try:
                async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
                    resp = await client.post(endpoint, data={"data": query})
                    resp.raise_for_status()
                    for el in resp.json().get("elements", []):
                        tags = el.get("tags", {})
                        name = tags.get("name")
                        if not name:
                            continue
                        lat = el.get("lat") or el.get("center", {}).get("lat")
                        lon = el.get("lon") or el.get("center", {}).get("lon")
                        if lat is None or lon is None:
                            continue
                        lat, lon = float(lat), float(lon)
                        el_amenities = []
                        if tags.get("internet_access") in {"wlan", "yes", "wifi"}:
                            el_amenities.append("wifi")
                        if tags.get("air_conditioning") == "yes":
                            el_amenities.append("ac")
                        if tags.get("parking") or tags.get("amenity") == "parking":
                            el_amenities.append("parking")
                        if tags.get("wheelchair") == "yes":
                            el_amenities.append("wheelchair")

                        hotels.append(
                            {
                                "name": name,
                                "address": ", ".join(
                                    filter(None, [tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:city")])
                                )
                                or geo["name"],
                                "phone": tags.get("phone") or tags.get("contact:phone") or "",
                                "rating": float(tags["stars"]) if tags.get("stars", "").replace(".", "", 1).isdigit() else None,
                                "reviews_count": None,
                                "photo_url": "",
                                "latitude": lat,
                                "longitude": lon,
                                "website": tags.get("website") or tags.get("contact:website") or "",
                                "category": tags.get("tourism", "hotel"),
                                "amenities": el_amenities,
                                "distance_km": haversine_km(lat0, lon0, lat, lon),
                                "price": None,
                                "price_display": "Check price on provider",
                                "currency": "USD",
                                "data_label": "openstreetmap_live",
                                "external_redirect_url": booking_redirect,
                            }
                        )
                    if hotels:
                        break
            except Exception:
                continue

    # 4. Nominatim fallback if Overpass failed
    if not hotels:
        try:
            viewbox = f"{lon0 - 0.08},{lat0 + 0.08},{lon0 + 0.08},{lat0 - 0.08}"
            async with httpx.AsyncClient(timeout=8.0, headers={"User-Agent": USER_AGENT}) as client:
                resp = await client.get(
                    NOMINATIM_URL,
                    params={"q": "hotel", "format": "json", "limit": 15, "viewbox": viewbox, "bounded": 1, "extratags": 1},
                )
                resp.raise_for_status()
                for r in resp.json():
                    plat, plon = float(r["lat"]), float(r["lon"])
                    name = r.get("name") or r.get("display_name", "").split(",")[0].strip()
                    if not name:
                        continue
                    extra = r.get("extratags") or {}
                    hotels.append(
                        {
                            "name": name,
                            "address": ", ".join(r.get("display_name", "").split(",")[1:3]).strip() or geo["name"],
                            "phone": extra.get("phone") or "",
                            "rating": None,
                            "reviews_count": None,
                            "photo_url": "",
                            "latitude": plat,
                            "longitude": plon,
                            "website": extra.get("website") or "",
                            "category": "hotel",
                            "amenities": [],
                            "distance_km": haversine_km(lat0, lon0, plat, plon),
                            "price": None,
                            "price_display": "Check price on provider",
                            "currency": "USD",
                            "data_label": "openstreetmap_nominatim",
                            "external_redirect_url": booking_redirect,
                        }
                    )
                if hotels:
                    source_used = "openstreetmap_nominatim"
        except Exception:
            pass

    # Apply filters strictly (price filters only apply to listings with known comparable prices)
    req_amenities = {a.strip().lower() for a in (amenities or []) if a.strip()}
    filtered = []
    for h in hotels:
        if h["price"] is not None:
            if min_price is not None and h["price"] < min_price:
                continue
            if max_price is not None and h["price"] > max_price:
                continue
        if min_rating is not None:
            if h["rating"] is None or h["rating"] < min_rating:
                continue
        if category and category != "all" and h["category"] != category:
            continue
        if req_amenities and not req_amenities.issubset(set(h["amenities"])):
            continue
        if max_distance_km is not None and h["distance_km"] is not None:
            if h["distance_km"] > max_distance_km:
                continue
        filtered.append(h)

    if sort_by == "price":
        filtered.sort(key=lambda x: (x["price"] is None, x["price"] or 0.0))
    elif sort_by == "rating":
        filtered.sort(key=lambda x: (x["rating"] is None, -(x["rating"] or 0.0)))
    else:
        filtered.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 9999.0))

    notice = (
        "Live room pricing from Duffel Stays Sandbox."
        if source_used == "duffel_stays_sandbox"
        else "Real hotels discovered via OpenStreetMap/Google Places. Live room pricing requires Duffel Stays or Booking API credentials; use 'Check price on provider'."
    )

    return {
        "destination": geo["name"],
        "source": source_used,
        "last_updated": now_iso,
        "notice": notice,
        "hotels": filtered[:20],
    }
