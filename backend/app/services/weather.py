from datetime import date, datetime, timedelta, timezone
from typing import Any
import httpx
from app.services.cache import weather_cache


GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    80: "Rain showers",
    95: "Thunderstorm",
}


async def geocode_city(city: str) -> dict[str, Any] | None:
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(GEOCODE_URL, params={"name": city, "count": 1, "language": "en"})
            resp.raise_for_status()
            results = resp.json().get("results") or []
            if not results:
                return None
            top = results[0]
            return {
                "name": top.get("name", city),
                "country": top.get("country", ""),
                "latitude": float(top["latitude"]),
                "longitude": float(top["longitude"]),
            }
    except Exception:
        return None


async def fetch_weather(
    city: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    cache_key = f"w:{city.strip().lower()}:{start_date}:{end_date}"
    cached = weather_cache.get(cache_key)
    if cached is not None:
        return cached

    now_iso = datetime.now(timezone.utc).isoformat()
    geo = await geocode_city(city)
    if not geo:
        return {
            "city": city,
            "data_label": "unavailable",
            "source": "Open-Meteo",
            "last_updated": now_iso,
            "latitude": None,
            "longitude": None,
            "daily": [],
            "advisory": "Could not geocode destination for weather forecast.",
        }

    # Open-Meteo supports forecasts up to 16 days from today
    today = date.today()
    max_forecast_date = today + timedelta(days=15)
    if start_date:
        try:
            req_start = date.fromisoformat(start_date)
            if req_start > max_forecast_date:
                return {
                    "city": geo["name"],
                    "country": geo["country"],
                    "data_label": "out_of_forecast_range",
                    "source": "Open-Meteo",
                    "last_updated": now_iso,
                    "latitude": geo["latitude"],
                    "longitude": geo["longitude"],
                    "daily": [],
                    "advisory": (
                        f"Trip starts on {start_date}, which is beyond Open-Meteo's 16-day forecast window "
                        f"(up to {max_forecast_date.isoformat()}). Live forecast will be available closer to departure."
                    ),
                }
        except ValueError:
            pass

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                FORECAST_URL,
                params={
                    "latitude": geo["latitude"],
                    "longitude": geo["longitude"],
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "timezone": "auto",
                    "forecast_days": 16,
                },
            )
            resp.raise_for_status()
            data = resp.json().get("daily", {})
            dates = data.get("time", [])
            codes = data.get("weather_code", [])
            tmax = data.get("temperature_2m_max", [])
            tmin = data.get("temperature_2m_min", [])
            precip = data.get("precipitation_probability_max", [])

            daily = []
            rain_days = 0
            for i, d in enumerate(dates):
                if start_date and d < start_date:
                    continue
                if end_date and d > end_date:
                    continue
                code = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
                prob = int(precip[i]) if i < len(precip) and precip[i] is not None else 0
                is_rain = prob >= 50 or code in {51, 53, 61, 63, 65, 80, 95}
                if is_rain:
                    rain_days += 1
                daily.append(
                    {
                        "date": d,
                        "temp_max_c": float(tmax[i]) if i < len(tmax) else None,
                        "temp_min_c": float(tmin[i]) if i < len(tmin) else None,
                        "precipitation_prob": prob,
                        "condition": WMO_CODES.get(code, f"Weather code {code}"),
                        "is_rain_alert": is_rain,
                    }
                )

            if not daily and dates:
                # Fallback to next 7 days if trip dates only partially overlap
                for i in range(min(7, len(dates))):
                    code = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
                    prob = int(precip[i]) if i < len(precip) and precip[i] is not None else 0
                    is_rain = prob >= 50 or code in {51, 53, 61, 63, 65, 80, 95}
                    if is_rain:
                        rain_days += 1
                    daily.append(
                        {
                            "date": dates[i],
                            "temp_max_c": float(tmax[i]) if i < len(tmax) else None,
                            "temp_min_c": float(tmin[i]) if i < len(tmin) else None,
                            "precipitation_prob": prob,
                            "condition": WMO_CODES.get(code, f"Weather code {code}"),
                            "is_rain_alert": is_rain,
                        }
                    )

            advisory = (
                f"Rain expected on {rain_days} day(s) — prefer indoor venues on wet days."
                if rain_days > 0
                else "Mostly dry forecast within the supported Open-Meteo window."
            )
            result = {
                "city": geo["name"],
                "country": geo["country"],
                "data_label": "live_open_meteo",
                "source": "Open-Meteo",
                "last_updated": now_iso,
                "latitude": geo["latitude"],
                "longitude": geo["longitude"],
                "daily": daily[:7],
                "advisory": advisory,
            }
            weather_cache.set(cache_key, result, ttl_seconds=900)
            return result
    except Exception as exc:
        return {
            "city": geo["name"],
            "country": geo["country"],
            "data_label": "unavailable",
            "source": "Open-Meteo",
            "last_updated": now_iso,
            "latitude": geo["latitude"],
            "longitude": geo["longitude"],
            "daily": [],
            "advisory": f"Live Open-Meteo request failed ({exc}).",
        }
