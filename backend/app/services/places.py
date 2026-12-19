import asyncio
from datetime import datetime, timezone
from typing import Any
import httpx
from app.config import get_settings
from app.services.cache import TTLCache
from app.services.maps import NOMINATIM_URL, OVERPASS_URL, USER_AGENT, haversine_km, resolve_place


places_cache = TTLCache(max_size=128)
WIKI_API_URL = "https://en.wikipedia.org/w/api.php"
WIKI_HEADERS = {"User-Agent": "TravelMindAI/1.0 (https://github.com/travelmindai; travelmind@example.com)"}


def _classify_osm_tags(tags: dict[str, str]) -> tuple[str, int, bool, str]:
    tourism = tags.get("tourism", "")
    historic = tags.get("historic", "")
    leisure = tags.get("leisure", "")
    amenity = tags.get("amenity", "")
    shop = tags.get("shop", "")

    if tourism in {"museum", "gallery"}:
        return "sightseeing", 90, True, "Morning"
    if tourism in {"attraction", "viewpoint", "zoo", "theme_park"} or historic:
        return "sightseeing", 75, False, "Morning"
    if leisure in {"park", "garden", "nature_reserve"}:
        return "activity", 60, False, "Afternoon"
    if amenity in {"restaurant", "cafe", "food_court"}:
        return "food", 60, True, "Evening"
    if amenity == "marketplace" or shop in {"mall", "department_store"}:
        return "activity", 75, True, "Afternoon"
    if amenity == "place_of_worship":
        return "sightseeing", 45, True, "Morning"
    return "sightseeing", 60, False, "Afternoon"


async def _fetch_overpass_places(lat0: float, lon0: float, radius_m: int, city_name: str) -> list[dict[str, Any]]:
    query = f"""
    [out:json][timeout:6];
    (
      nwr["tourism"~"attraction|museum|gallery|viewpoint|zoo|theme_park"](around:{radius_m},{lat0},{lon0});
      nwr["historic"](around:{radius_m},{lat0},{lon0});
      nwr["leisure"~"park|garden|nature_reserve"](around:{radius_m},{lat0},{lon0});
      nwr["amenity"~"restaurant|cafe|marketplace|place_of_worship"](around:{radius_m},{lat0},{lon0});
    );
    out center 35;
    """
    for endpoint in (OVERPASS_URL, "https://overpass.kumi.systems/api/interpreter"):
        try:
            async with httpx.AsyncClient(timeout=7.0, headers={"User-Agent": USER_AGENT}) as client:
                resp = await client.post(endpoint, data={"data": query})
                resp.raise_for_status()
                places = []
                for el in resp.json().get("elements", []):
                    tags = el.get("tags", {})
                    name = tags.get("name") or tags.get("name:en")
                    if not name:
                        continue
                    plat = el.get("lat") or el.get("center", {}).get("lat")
                    plon = el.get("lon") or el.get("center", {}).get("lon")
                    if plat is None or plon is None:
                        continue
                    plat, plon = float(plat), float(plon)
                    cat, dur, indoor, best = _classify_osm_tags(tags)
                    addr = ", ".join(
                        filter(None, [tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:city")])
                    ) or city_name
                    places.append(
                        {
                            "name": name,
                            "category": cat,
                            "description": tags.get("description") or f"Real {tags.get('tourism') or tags.get('historic') or tags.get('leisure') or tags.get('amenity') or 'place'} in {city_name}.",
                            "address": addr,
                            "latitude": plat,
                            "longitude": plon,
                            "opening_hours": tags.get("opening_hours", ""),
                            "estimated_duration_mins": dur,
                            "best_time": best,
                            "is_indoor": indoor,
                            "provider_id": f"osm:{el.get('type', 'node')}/{el.get('id', '')}",
                            "source": "openstreetmap_overpass",
                            "distance_km": haversine_km(lat0, lon0, plat, plon),
                        }
                    )
                if places:
                    return places
        except Exception:
            continue
    return []


async def _fetch_wikipedia_places(lat0: float, lon0: float, radius_m: int, city_name: str) -> list[dict[str, Any]]:
    try:
        async with httpx.AsyncClient(timeout=7.0, headers=WIKI_HEADERS) as client:
            resp = await client.get(
                WIKI_API_URL,
                params={
                    "action": "query",
                    "list": "geosearch",
                    "gscoord": f"{lat0}|{lon0}",
                    "gsradius": min(radius_m, 10000),
                    "gslimit": 15,
                    "format": "json",
                },
            )
            resp.raise_for_status()
            rows = resp.json().get("query", {}).get("geosearch", [])
            if not rows:
                return []
            page_ids = "|".join(str(r["pageid"]) for r in rows[:12])
            detail_resp = await client.get(
                WIKI_API_URL,
                params={
                    "action": "query",
                    "pageids": page_ids,
                    "prop": "extracts",
                    "exintro": 1,
                    "explaintext": 1,
                    "exsentences": 2,
                    "format": "json",
                },
            )
            pages = detail_resp.json().get("query", {}).get("pages", {}) if detail_resp.status_code == 200 else {}
            places = []
            for r in rows:
                pid = str(r["pageid"])
                title = r.get("title", "")
                if not title or title.lower() == city_name.split(",")[0].strip().lower():
                    continue
                extract = (pages.get(pid, {}).get("extract") or "").strip()
                lower = (title + " " + extract).lower()
                non_tourist = (
                    "university", "college", "school", "institute", "constituency",
                    "vidhan sabha", "lok sabha", "hospital", "clinic", "railway station",
                    "airport", "municipal", "district", "tehsil", "embassy",
                )
                tourist_keep = (
                    "museum", "temple", "mandir", "fort", "palace", "monument",
                    "park", "garden", "lake", "heritage", "historic", "cathedral",
                    "mosque", "shrine", "zoo", "gallery", "stupa", "tower", "arch",
                )
                if any(k in title.lower() for k in non_tourist) and not any(k in lower for k in tourist_keep):
                    continue
                plat, plon = float(r["lat"]), float(r["lon"])
                cat = "activity" if any(k in lower for k in ("park", "garden", "lake", "market")) else "sightseeing"
                places.append(
                    {
                        "name": title,
                        "category": cat,
                        "description": extract[:240] if extract else f"Notable landmark near {city_name}.",
                        "address": city_name,
                        "latitude": plat,
                        "longitude": plon,
                        "opening_hours": "",
                        "estimated_duration_mins": 75,
                        "best_time": "Morning",
                        "is_indoor": any(k in lower for k in ("museum", "temple", "mandir", "church", "mosque", "palace")),
                        "provider_id": f"wiki:{pid}",
                        "source": "wikipedia_geosearch",
                        "distance_km": round(float(r.get("dist", 0)) / 1000.0, 2),
                    }
                )
            return places
    except Exception:
        return []


async def _fetch_nominatim_pois(lat0: float, lon0: float, city_name: str, q: str, cat: str) -> list[dict[str, Any]]:
    try:
        delta = 0.08
        viewbox = f"{lon0 - delta},{lat0 + delta},{lon0 + delta},{lat0 - delta}"
        async with httpx.AsyncClient(timeout=7.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(
                NOMINATIM_URL,
                params={"q": q, "format": "json", "limit": 8, "viewbox": viewbox, "bounded": 1},
            )
            resp.raise_for_status()
            places = []
            for r in resp.json():
                if r.get("class") == "highway":
                    continue
                name = r.get("name") or r.get("display_name", "").split(",")[0].strip()
                if not name or name.lower().endswith((" rd", " road", " marg", " street", " highway")):
                    continue
                plat, plon = float(r["lat"]), float(r["lon"])
                places.append(
                    {
                        "name": name,
                        "category": cat,
                        "description": f"Real {q} in {city_name} (OpenStreetMap).",
                        "address": ", ".join(r.get("display_name", "").split(",")[1:3]).strip() or city_name,
                        "latitude": plat,
                        "longitude": plon,
                        "opening_hours": "",
                        "estimated_duration_mins": 60,
                        "best_time": "Evening" if cat == "food" else "Afternoon",
                        "is_indoor": cat == "food",
                        "provider_id": f"osm:{r.get('osm_type', 'node')}/{r.get('osm_id', '')}",
                        "source": "openstreetmap_nominatim",
                        "distance_km": haversine_km(lat0, lon0, plat, plon),
                    }
                )
            return places
    except Exception:
        return []


async def fetch_real_places(destination: str) -> dict[str, Any]:
    """Discover real, verified attractions, parks, markets, and restaurants for a destination."""
    cache_key = f"places:{destination.strip().lower()}"
    cached = places_cache.get(cache_key)
    if cached is not None:
        return cached

    now_iso = datetime.now(timezone.utc).isoformat()
    settings = get_settings()
    geo = await resolve_place(destination)
    if not geo["is_verified"] or geo["latitude"] is None or geo["longitude"] is None:
        return {"destination": destination, "source": "unavailable", "last_updated": now_iso, "places": []}

    lat0, lon0 = float(geo["latitude"]), float(geo["longitude"])
    city_name = geo["name"]
    collected: list[dict[str, Any]] = []

    # 1. Google Places if key is configured
    if settings.google_maps_api_key.strip():
        for q_str, cat in [
            (f"tourist attractions in {destination}", "sightseeing"),
            (f"museums and parks in {destination}", "activity"),
            (f"popular restaurants in {destination}", "food"),
        ]:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(
                        "https://maps.googleapis.com/maps/api/place/textsearch/json",
                        params={"query": q_str, "key": settings.google_maps_api_key.strip()},
                    )
                    resp.raise_for_status()
                    for r in (resp.json().get("results") or [])[:8]:
                        loc = r.get("geometry", {}).get("location", {})
                        if "lat" not in loc:
                            continue
                        plat, plon = float(loc["lat"]), float(loc["lng"])
                        collected.append(
                            {
                                "name": r.get("name"),
                                "category": cat,
                                "description": f"Rated {r.get('rating', 'N/A')} ({r.get('user_ratings_total', 0)} reviews) in {city_name}.",
                                "address": r.get("formatted_address", city_name),
                                "latitude": plat,
                                "longitude": plon,
                                "opening_hours": "Open now" if r.get("opening_hours", {}).get("open_now") else "",
                                "estimated_duration_mins": 75 if cat != "food" else 60,
                                "best_time": "Evening" if cat == "food" else "Morning",
                                "is_indoor": cat == "food",
                                "provider_id": f"google:{r.get('place_id', '')}",
                                "source": "google_places",
                                "distance_km": haversine_km(lat0, lon0, plat, plon),
                            }
                        )
            except Exception:
                continue

    # 2. Parallel Overpass + Nominatim POIs (physical map places only — never Wikipedia events)
    if not collected:
        overpass_res, food_res, park_res, temple_res, museum_res = await asyncio.gather(
            _fetch_overpass_places(lat0, lon0, 12000, city_name),
            _fetch_nominatim_pois(lat0, lon0, city_name, "restaurant", "food"),
            _fetch_nominatim_pois(lat0, lon0, city_name, "park", "activity"),
            _fetch_nominatim_pois(lat0, lon0, city_name, "temple", "sightseeing"),
            _fetch_nominatim_pois(lat0, lon0, city_name, "museum", "sightseeing"),
        )
        collected.extend(overpass_res)
        collected.extend(food_res)
        collected.extend(park_res)
        collected.extend(temple_res)
        collected.extend(museum_res)

    # Deduplicate by lowercase name while preserving richest metadata
    dedup: dict[str, dict[str, Any]] = {}
    for p in collected:
        key = p["name"].strip().lower()
        if not key:
            continue
        if key not in dedup or (len(p.get("description", "")) > len(dedup[key].get("description", ""))):
            dedup[key] = p

    # Prioritize Wikipedia landmarks & Overpass attractions over generic Nominatim POIs
    source_rank = {
        "google_places": 0,
        "wikipedia_geosearch": 1,
        "openstreetmap_overpass": 2,
        "openstreetmap_nominatim": 3,
    }
    places = sorted(
        dedup.values(),
        key=lambda x: (source_rank.get(x.get("source", ""), 4), x.get("distance_km", 999.0)),
    )
    result = {
        "destination": city_name,
        "source": places[0]["source"] if places else "unavailable",
        "last_updated": now_iso,
        "places": places[:30],
    }
    if places:
        places_cache.set(cache_key, result, ttl_seconds=3600)
    return result
