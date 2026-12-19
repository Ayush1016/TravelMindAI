from datetime import datetime, timezone
import math
from typing import Any
import httpx
from app.config import get_settings
from app.services.cache import TTLCache, geocode_cache
from app.services.weather import geocode_city


nearby_cache = TTLCache(max_size=128)


NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_ROUTE_URL = "https://router.project-osrm.org/route/v1/driving"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "TravelMindAI/1.0 (local-portfolio-project)"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


async def resolve_place(place: str) -> dict[str, Any]:
    """Geocode a real place with TTL cache. Never fabricates coordinates if lookup fails."""
    cache_key = f"geo:{place.strip().lower()}"
    cached = geocode_cache.get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    if settings.google_maps_api_key.strip():
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    "https://maps.googleapis.com/maps/api/geocode/json",
                    params={"address": place, "key": settings.google_maps_api_key.strip()},
                )
                resp.raise_for_status()
                results = resp.json().get("results") or []
                if results:
                    loc = results[0]["geometry"]["location"]
                    return {
                        "name": results[0].get("formatted_address", place),
                        "latitude": float(loc["lat"]),
                        "longitude": float(loc["lng"]),
                        "is_verified": True,
                        "source": "google_maps",
                    }
        except Exception:
            pass

    # Fast city-level geocoding via Open-Meteo (no 1 req/s Nominatim rate limit)
    geo = await geocode_city(place)
    if geo:
        res = {
            "name": f"{geo['name']}, {geo['country']}".strip(", "),
            "latitude": geo["latitude"],
            "longitude": geo["longitude"],
            "is_verified": True,
            "source": "open_meteo_geocoding",
        }
        geocode_cache.set(cache_key, res, ttl_seconds=3600)
        return res

    # Fallback to Nominatim (OpenStreetMap) for specific landmarks/addresses
    try:
        async with httpx.AsyncClient(timeout=8.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(NOMINATIM_URL, params={"q": place, "format": "json", "limit": 1})
            resp.raise_for_status()
            rows = resp.json()
            if rows:
                return {
                    "name": rows[0].get("display_name", place),
                    "latitude": float(rows[0]["lat"]),
                    "longitude": float(rows[0]["lon"]),
                    "is_verified": True,
                    "source": "nominatim_osm",
                }
    except Exception:
        pass

    # Never invent artificial coordinates
    return {
        "name": place,
        "latitude": None,
        "longitude": None,
        "is_verified": False,
        "source": "unverified",
    }


async def autocomplete_places(query: str) -> list[dict[str, Any]]:
    if len(query.strip()) < 2:
        return []
    settings = get_settings()
    if settings.google_maps_api_key.strip():
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(
                    "https://maps.googleapis.com/maps/api/place/autocomplete/json",
                    params={"input": query, "types": "(cities)", "key": settings.google_maps_api_key.strip()},
                )
                resp.raise_for_status()
                preds = resp.json().get("predictions") or []
                return [{"label": p["description"], "source": "google_places"} for p in preds[:6]]
        except Exception:
            pass

    try:
        async with httpx.AsyncClient(timeout=6.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(
                NOMINATIM_URL,
                params={"q": query, "format": "json", "limit": 6, "addressdetails": 1},
            )
            resp.raise_for_status()
            return [
                {
                    "label": r.get("display_name", query),
                    "latitude": float(r["lat"]),
                    "longitude": float(r["lon"]),
                    "source": "nominatim_osm",
                }
                for r in resp.json()
            ]
    except Exception:
        return []


async def compute_route(origin: str, destination: str) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    p1 = await resolve_place(origin)
    p2 = await resolve_place(destination)

    if not p1["is_verified"] or not p2["is_verified"]:
        return {
            "origin": p1["name"],
            "destination": p2["name"],
            "origin_coords": None,
            "destination_coords": None,
            "distance_km": None,
            "duration_minutes": None,
            "duration_text": "Route unavailable (unverified location)",
            "geometry": [],
            "source": "unavailable",
            "last_updated": now_iso,
        }

    settings = get_settings()
    if settings.google_maps_api_key.strip():
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    "https://maps.googleapis.com/maps/api/distancematrix/json",
                    params={
                        "origins": f"{p1['latitude']},{p1['longitude']}",
                        "destinations": f"{p2['latitude']},{p2['longitude']}",
                        "key": settings.google_maps_api_key.strip(),
                    },
                )
                resp.raise_for_status()
                elem = resp.json().get("rows", [{}])[0].get("elements", [{}])[0]
                if elem.get("status") == "OK":
                    return {
                        "origin": p1["name"],
                        "destination": p2["name"],
                        "origin_coords": {"lat": p1["latitude"], "lng": p1["longitude"]},
                        "destination_coords": {"lat": p2["latitude"], "lng": p2["longitude"]},
                        "distance_km": round(elem["distance"]["value"] / 1000.0, 2),
                        "duration_minutes": round(elem["duration"]["value"] / 60.0),
                        "duration_text": elem["duration"]["text"],
                        "geometry": [
                            [p1["latitude"], p1["longitude"]],
                            [p2["latitude"], p2["longitude"]],
                        ],
                        "source": "google_maps_distance_matrix",
                        "last_updated": now_iso,
                    }
        except Exception:
            pass

    # OSRM Public Routing API (actual road distance, duration & geometry)
    try:
        coords_str = f"{p1['longitude']},{p1['latitude']};{p2['longitude']},{p2['latitude']}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{OSRM_ROUTE_URL}/{coords_str}",
                params={"overview": "simplified", "geometries": "geojson"},
            )
            resp.raise_for_status()
            routes = resp.json().get("routes") or []
            if routes:
                r = routes[0]
                dist_km = round(r["distance"] / 1000.0, 2)
                dur_min = round(r["duration"] / 60.0)
                hrs, mins = divmod(dur_min, 60)
                dur_text = f"{hrs}h {mins}m (driving)" if hrs else f"{mins}m (driving)"
                geom = [[pt[1], pt[0]] for pt in r.get("geometry", {}).get("coordinates", [])]
                return {
                    "origin": p1["name"],
                    "destination": p2["name"],
                    "origin_coords": {"lat": p1["latitude"], "lng": p1["longitude"]},
                    "destination_coords": {"lat": p2["latitude"], "lng": p2["longitude"]},
                    "distance_km": dist_km,
                    "duration_minutes": dur_min,
                    "duration_text": dur_text,
                    "geometry": geom,
                    "source": "osrm_live_routing",
                    "last_updated": now_iso,
                }
    except Exception:
        pass

    dist = haversine_km(p1["latitude"], p1["longitude"], p2["latitude"], p2["longitude"])
    return {
        "origin": p1["name"],
        "destination": p2["name"],
        "origin_coords": {"lat": p1["latitude"], "lng": p1["longitude"]},
        "destination_coords": {"lat": p2["latitude"], "lng": p2["longitude"]},
        "distance_km": dist,
        "duration_minutes": None,
        "duration_text": "Road routing unavailable; straight-line distance shown",
        "geometry": [
            [p1["latitude"], p1["longitude"]],
            [p2["latitude"], p2["longitude"]],
        ],
        "source": "haversine_fallback",
        "last_updated": now_iso,
    }


async def search_nearby_places(
    city: str,
    category: str = "restaurant",
    radius_m: int = 3000,
) -> dict[str, Any]:
    """Fetch real nearby restaurants, hospitals, pharmacies, or ATMs via Google Places, Overpass, or Nominatim."""
    cache_key = f"nb:{city.strip().lower()}:{category}:{radius_m}"
    cached = nearby_cache.get(cache_key)
    if cached is not None:
        return cached

    now_iso = datetime.now(timezone.utc).isoformat()
    settings = get_settings()
    geo = await resolve_place(city)
    if not geo["is_verified"] or geo["latitude"] is None or geo["longitude"] is None:
        return {"city": city, "category": category, "source": "unavailable", "last_updated": now_iso, "places": []}

    lat0, lon0 = float(geo["latitude"]), float(geo["longitude"])

    # 1. Google Places API fallback/primary if key is configured
    if settings.google_maps_api_key.strip():
        try:
            g_type_map = {
                "restaurant": "restaurant",
                "hospital": "hospital",
                "pharmacy": "pharmacy",
                "atm": "atm",
            }
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
                    params={
                        "location": f"{lat0},{lon0}",
                        "radius": radius_m,
                        "type": g_type_map.get(category, "restaurant"),
                        "key": settings.google_maps_api_key.strip(),
                    },
                )
                resp.raise_for_status()
                results = resp.json().get("results") or []
                places = []
                for r in results[:12]:
                    loc = r.get("geometry", {}).get("location", {})
                    if "lat" not in loc or "lng" not in loc:
                        continue
                    plat, plon = float(loc["lat"]), float(loc["lng"])
                    places.append(
                        {
                            "name": r.get("name", "Unnamed"),
                            "category": category,
                            "address": r.get("vicinity") or geo["name"],
                            "phone": "",
                            "website": "",
                            "latitude": plat,
                            "longitude": plon,
                            "distance_km": haversine_km(lat0, lon0, plat, plon),
                            "source": "google_places",
                        }
                    )
                if places:
                    places.sort(key=lambda x: x["distance_km"])
                    return {
                        "city": geo["name"],
                        "category": category,
                        "source": "google_places",
                        "last_updated": now_iso,
                        "places": places,
                    }
        except Exception:
            pass

    # 2. Overpass API (primary + mirror) with nwr (nodes, ways, relations)
    tag_map = {
        "restaurant": 'nwr["amenity"~"restaurant|cafe"]',
        "hospital": 'nwr["amenity"~"hospital|clinic"]',
        "pharmacy": 'nwr["amenity"="pharmacy"]',
        "atm": 'nwr["amenity"~"atm|bank"]',
    }
    osm_filter = tag_map.get(category, 'nwr["amenity"="restaurant"]')
    query = f"""
    [out:json][timeout:8];
    (
      {osm_filter}(around:{radius_m},{lat0},{lon0});
    );
    out center 20;
    """
    for endpoint in (OVERPASS_URL, "https://overpass.kumi.systems/api/interpreter"):
        try:
            async with httpx.AsyncClient(timeout=5.0, headers={"User-Agent": USER_AGENT}) as client:
                resp = await client.post(endpoint, data={"data": query})
                resp.raise_for_status()
                elements = resp.json().get("elements", [])
                places = []
                for el in elements:
                    tags = el.get("tags", {})
                    name = tags.get("name") or tags.get("operator")
                    if not name:
                        continue
                    plat = el.get("lat") or el.get("center", {}).get("lat")
                    plon = el.get("lon") or el.get("center", {}).get("lon")
                    if plat is None or plon is None:
                        continue
                    plat, plon = float(plat), float(plon)
                    places.append(
                        {
                            "name": name,
                            "category": category,
                            "address": ", ".join(
                                filter(None, [tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:city")])
                            )
                            or geo["name"],
                            "phone": tags.get("phone") or tags.get("contact:phone") or "",
                            "website": tags.get("website") or tags.get("contact:website") or "",
                            "latitude": plat,
                            "longitude": plon,
                            "distance_km": haversine_km(lat0, lon0, plat, plon),
                            "source": "openstreetmap_overpass",
                        }
                    )
                if places:
                    places.sort(key=lambda x: x["distance_km"])
                    res = {
                        "city": geo["name"],
                        "category": category,
                        "source": "openstreetmap_overpass",
                        "last_updated": now_iso,
                        "places": places[:12],
                    }
                    nearby_cache.set(cache_key, res, ttl_seconds=900)
                    return res
        except Exception:
            continue

    # 3. Nominatim bounded POI fallback (free OSM search when Overpass is rate-limited/slow)
    for attempt in range(2):
        try:
            delta = max(0.03, radius_m / 111000.0)
            viewbox = f"{lon0 - delta},{lat0 + delta},{lon0 + delta},{lat0 - delta}"
            async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
                resp = await client.get(
                    NOMINATIM_URL,
                    params={
                        "q": category,
                        "format": "json",
                        "limit": 12,
                        "viewbox": viewbox,
                        "bounded": 1,
                    },
                )
                if resp.status_code == 429 and attempt == 0:
                    import asyncio
                    await asyncio.sleep(1.1)
                    continue
                resp.raise_for_status()
            rows = resp.json()
            places = []
            for r in rows:
                plat, plon = float(r["lat"]), float(r["lon"])
                display = r.get("display_name", "")
                name = r.get("name") or display.split(",")[0].strip()
                if not name:
                    continue
                extra = r.get("extratags") or {}
                places.append(
                    {
                        "name": name,
                        "category": category,
                        "address": ", ".join(display.split(",")[1:3]).strip() or geo["name"],
                        "phone": extra.get("phone") or extra.get("contact:phone") or "",
                        "website": extra.get("website") or extra.get("contact:website") or "",
                        "latitude": plat,
                        "longitude": plon,
                        "distance_km": haversine_km(lat0, lon0, plat, plon),
                        "source": "openstreetmap_nominatim",
                    }
                )
                if places:
                    places.sort(key=lambda x: x["distance_km"])
                    res = {
                        "city": geo["name"],
                        "category": category,
                        "source": "openstreetmap_nominatim",
                        "last_updated": now_iso,
                        "places": places[:12],
                    }
                    nearby_cache.set(cache_key, res, ttl_seconds=900)
                    return res
        except Exception:
            if attempt == 0:
                import asyncio
                await asyncio.sleep(1.0)
                continue
            break

    return {"city": geo["name"], "category": category, "source": "unavailable", "last_updated": now_iso, "places": []}


async def compute_itinerary_route(waypoints: list[tuple[float, float]]) -> dict[str, Any]:
    """Compute multi-stop route in visit order using OSRM (free) or haversine fallback."""
    now_iso = datetime.now(timezone.utc).isoformat()
    if len(waypoints) < 2:
        return {
            "distance_km": 0.0,
            "duration_minutes": 0,
            "duration_text": "0m",
            "geometry": [[w[0], w[1]] for w in waypoints],
            "source": "insufficient_waypoints",
            "last_updated": now_iso,
        }

    coords_str = ";".join(f"{lon},{lat}" for lat, lon in waypoints)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{OSRM_ROUTE_URL}/{coords_str}",
                params={"overview": "simplified", "geometries": "geojson"},
            )
            resp.raise_for_status()
            routes = resp.json().get("routes") or []
            if routes:
                r = routes[0]
                dist_km = round(r["distance"] / 1000.0, 2)
                dur_min = round(r["duration"] / 60.0)
                hrs, mins = divmod(dur_min, 60)
                dur_text = f"{hrs}h {mins}m" if hrs else f"{mins}m"
                geom = [[pt[1], pt[0]] for pt in r.get("geometry", {}).get("coordinates", [])]
                return {
                    "distance_km": dist_km,
                    "duration_minutes": dur_min,
                    "duration_text": dur_text,
                    "geometry": geom,
                    "source": "osrm_visit_order",
                    "last_updated": now_iso,
                }
    except Exception:
        pass

    total_km = sum(
        haversine_km(waypoints[i][0], waypoints[i][1], waypoints[i + 1][0], waypoints[i + 1][1])
        for i in range(len(waypoints) - 1)
    )
    return {
        "distance_km": round(total_km, 2),
        "duration_minutes": None,
        "duration_text": "Straight-line estimate (OSRM unavailable)",
        "geometry": [[w[0], w[1]] for w in waypoints],
        "source": "haversine_fallback",
        "last_updated": now_iso,
    }


async def check_streetview_availability(lat: float, lng: float) -> dict[str, Any]:
    """Check Google Street View panorama availability (free Metadata API) before loading preview."""
    settings = get_settings()
    interactive_url = f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat},{lng}"
    if not settings.google_maps_api_key.strip():
        return {
            "available": False,
            "reason": "GOOGLE_MAPS_API_KEY not configured; falling back to normal map.",
            "interactive_url": interactive_url,
            "source": "unconfigured",
        }
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://maps.googleapis.com/maps/api/streetview/metadata",
                params={"location": f"{lat},{lng}", "key": settings.google_maps_api_key.strip()},
            )
            resp.raise_for_status()
            data = resp.json()
            available = data.get("status") == "OK"
            return {
                "available": available,
                "pano_id": data.get("pano_id", ""),
                "date": data.get("date", ""),
                "reason": "" if available else f"No Street View panorama at this location ({data.get('status')}).",
                "interactive_url": interactive_url,
                "source": "google_streetview_metadata",
            }
    except Exception as exc:
        return {
            "available": False,
            "reason": f"Street View metadata check failed ({exc}).",
            "interactive_url": interactive_url,
            "source": "error",
        }
