import json
from typing import Any


def generate_packing_list(destination: str, weather_snapshot_json: str) -> list[dict[str, str]]:
    items = [
        {"item_name": "Passport / Government ID & Tickets", "category": "documents"},
        {"item_name": "Phone charger & power bank", "category": "electronics"},
        {"item_name": "Reusable water bottle", "category": "essentials"},
        {"item_name": "Basic first-aid & personal medications", "category": "health"},
        {"item_name": "Comfortable walking shoes", "category": "clothing"},
    ]
    try:
        weather = json.loads(weather_snapshot_json or "{}")
    except Exception:
        weather = {}

    daily: list[dict[str, Any]] = weather.get("daily", [])
    has_rain = any(d.get("is_rain_alert") for d in daily)
    temps_max = [d.get("temp_max_c") for d in daily if d.get("temp_max_c") is not None]
    temps_min = [d.get("temp_min_c") for d in daily if d.get("temp_min_c") is not None]

    if has_rain:
        items.append({"item_name": "Compact umbrella / rain jacket", "category": "weather"})
        items.append({"item_name": "Waterproof pouch for electronics", "category": "weather"})

    if temps_max and max(temps_max) >= 28:
        items.append({"item_name": "Sunscreen, sunglasses & sun hat", "category": "weather"})
        items.append({"item_name": "Lightweight breathable shirts", "category": "clothing"})

    if temps_min and min(temps_min) <= 12:
        items.append({"item_name": "Warm jacket / layering fleece", "category": "clothing"})
        items.append({"item_name": "Warm socks & scarf", "category": "clothing"})

    if not daily:
        items.append({"item_name": f"Destination weather check before packing ({destination})", "category": "weather"})

    return items
