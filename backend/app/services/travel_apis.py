
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.config import get_settings
from app.services.maps import compute_route


# ---------------------------------------------------------
# AIRPORT DATABASE
# ---------------------------------------------------------

OPERATIONAL_AIRPORTS: dict[str, tuple[str, str]] = {
    "london": ("LHR", "London Heathrow"),
    "new york": ("JFK", "John F. Kennedy Intl"),
    "paris": ("CDG", "Paris Charles de Gaulle"),
    "tokyo": ("HND", "Tokyo Haneda"),
    "dubai": ("DXB", "Dubai Intl"),
    "delhi": ("DEL", "Indira Gandhi Intl"),
    "new delhi": ("DEL", "Indira Gandhi Intl"),
    "mumbai": ("BOM", "Chhatrapati Shivaji Maharaj Intl"),
    "bengaluru": ("BLR", "Kempegowda Intl"),
    "bangalore": ("BLR", "Kempegowda Intl"),
    "patna": ("PAT", "Jay Prakash Narayan Intl"),
    "kolkata": ("CCU", "Netaji Subhas Chandra Bose Intl"),
    "hyderabad": ("HYD", "Rajiv Gandhi Intl"),
    "chennai": ("MAA", "Chennai Intl"),
    "rome": ("FCO", "Rome Fiumicino"),
    "singapore": ("SIN", "Singapore Changi"),
    "san francisco": ("SFO", "San Francisco Intl"),
    "boston": ("BOS", "Boston Logan Intl"),
}


def _match_airport(city: str) -> tuple[str, str] | None:
    lowered = city.strip().lower()

    # Prefer the longest match to avoid ambiguous city names.
    for key in sorted(OPERATIONAL_AIRPORTS, key=len, reverse=True):
        if key in lowered:
            return OPERATIONAL_AIRPORTS[key]

    return None


# ---------------------------------------------------------
# REDIRECT URLS
# ---------------------------------------------------------

def build_redirect_urls(
    origin: str,
    destination: str,
    depart_date: str,
    return_date: str,
) -> dict[str, str]:

    o = quote_plus(origin)
    d = quote_plus(destination)

    return {
        "flights_google": (
            f"https://www.google.com/travel/flights?"
            f"q=Flights+to+{d}+from+{o}+on+{depart_date}"
        ),
        "flights_skyscanner": (
            f"https://www.skyscanner.com/transport/flights/"
            f"?adults=1&oym={depart_date[:7].replace('-', '')}"
        ),
        "trains_irctc": "https://www.irctc.co.in/nget/train-search",
        "trains_trainline": (
            f"https://www.thetrainline.com/search/{o}/{d}/{depart_date}"
        ),
        "buses_redbus": "https://www.redbus.in/",
        "road_google_maps": (
            f"https://www.google.com/maps/dir/?api=1"
            f"&origin={o}&destination={d}"
        ),
        "hotels_booking": (
            f"https://www.booking.com/searchresults.html?"
            f"ss={d}&checkin={depart_date}&checkout={return_date}"
        ),
    }


# ---------------------------------------------------------
# DATE VALIDATION
# ---------------------------------------------------------

def _validate_travel_dates(
    depart_date: str,
    return_date: str | None = None,
) -> None:

    try:
        departure = datetime.strptime(depart_date, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Departure date must use YYYY-MM-DD format.") from exc

    if departure < datetime.now(timezone.utc).date():
        raise ValueError("Departure date cannot be in the past.")

    if return_date:
        try:
            returning = datetime.strptime(
                return_date, "%Y-%m-%d"
            ).date()
        except ValueError as exc:
            raise ValueError(
                "Return date must use YYYY-MM-DD format."
            ) from exc

        if returning <= departure:
            raise ValueError(
                "Return date must be after departure date."
            )


# ---------------------------------------------------------
# DUFFEL FLIGHT SEARCH
# ---------------------------------------------------------

async def _search_duffel_flights(
    origin_iata: str,
    dest_iata: str,
    depart_date: str,
    return_date: str | None,
    token: str,
    adults: int = 1,
) -> list[dict[str, Any]]:
    """
    Search Duffel for one-way or return flight offers.

    Uses Duffel API v2.
    """

    if not 1 <= adults <= 9:
        raise ValueError("Adults must be between 1 and 9.")

    _validate_travel_dates(depart_date, return_date)

    slices = [
        {
            "origin": origin_iata,
            "destination": dest_iata,
            "departure_date": depart_date,
        }
    ]

    # A return journey requires a second slice.
    if return_date:
        slices.append(
            {
                "origin": dest_iata,
                "destination": origin_iata,
                "departure_date": return_date,
            }
        )

    headers = {
        "Authorization": f"Bearer {token}",
        "Duffel-Version": "v2",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    payload = {
        "data": {
            "slices": slices,
            "passengers": [
                {"type": "adult"} for _ in range(adults)
            ],
            "cabin_class": "economy",
        }
    }

    async with httpx.AsyncClient(timeout=35.0) as client:

        response = await client.post(
            "https://api.duffel.com/air/offer_requests"
            "?return_offers=true",
            headers=headers,
            json=payload,
        )

        response.raise_for_status()

        response_data = response.json().get("data", {})
        offers = response_data.get("offers", [])

    results: list[dict[str, Any]] = []

    for offer in offers[:10]:

        offer_slices = []

        for flight_slice in offer.get("slices", []):

            segments = []

            for segment in flight_slice.get("segments", []):

                operating_carrier = (
                    segment.get("operating_carrier")
                    or segment.get("marketing_carrier")
                    or {}
                )

                origin = segment.get("origin") or {}
                destination = segment.get("destination") or {}

                segments.append({
                    "airline": operating_carrier.get("name"),
                    "flight_number": (
                        segment.get(
                            "operating_carrier_flight_number"
                        )
                        or segment.get(
                            "marketing_carrier_flight_number"
                        )
                    ),
                    "origin": origin.get("iata_code"),
                    "origin_name": origin.get("name"),
                    "destination": destination.get("iata_code"),
                    "destination_name": destination.get("name"),
                    "departure": segment.get("departing_at"),
                    "arrival": segment.get("arriving_at"),
                    "duration": segment.get("duration"),
                })

            slice_origin = flight_slice.get("origin") or {}
            slice_destination = flight_slice.get("destination") or {}

            offer_slices.append({
                "origin": slice_origin.get("iata_code"),
                "destination": slice_destination.get("iata_code"),
                "duration": flight_slice.get("duration"),
                "segments": segments,
                "stops": max(0, len(segments) - 1),
            })

        baggage = []

        for passenger in offer.get("passengers", []):

            for item in passenger.get("baggages", []):

                baggage.append({
                    "type": item.get("type"),
                    "quantity": item.get("quantity"),
                })

        owner = offer.get("owner") or {}

        amount = offer.get("total_amount", "0")
        currency = offer.get("total_currency", "USD")

        results.append({
            "booking_type": "flight",
            "provider": owner.get("name", "Unknown airline"),
            "title": f"{origin_iata} -> {dest_iata}",
            "price": float(amount),
            "price_display": f"{currency} {amount}",
            "currency": currency,
            "duration": (
                offer_slices[0].get("duration")
                if offer_slices
                else "Unknown"
            ),
            "duration_minutes": None,
            "departure_window": "Any",
            "data_label": "duffel_sandbox",
            "offer_id": offer.get("id"),
            "slices": offer_slices,
            "baggage": baggage,
            "expires_at": offer.get("expires_at"),
            "passenger_count": len(offer.get("passengers", [])),
            "live_mode": offer.get("live_mode", False),
        })

    return results


# ---------------------------------------------------------
# MAIN TRAVEL COMPARISON SERVICE
# ---------------------------------------------------------

async def compare_travel_options(
    origin: str,
    destination: str,
    depart_date: str,
    return_date: str,
    currency: str = "USD",
    mode_filter: str | None = None,
    max_price: float | None = None,
    max_duration_minutes: int | None = None,
    departure_window: str | None = None,
    adults: int = 1,
) -> dict[str, Any]:

    now_iso = datetime.now(timezone.utc).isoformat()

    settings = get_settings()

    redirects = build_redirect_urls(
        origin,
        destination,
        depart_date,
        return_date,
    )

    _validate_travel_dates(depart_date, return_date or None)

    route = await compute_route(origin, destination)

    dist_km = route.get("distance_km")
    drive_mins = route.get("duration_minutes")
    drive_text = route.get(
        "duration_text", "Check Google Maps"
    )

    origin_airport = _match_airport(origin)
    destination_airport = _match_airport(destination)

    flights: list[dict[str, Any]] = []
    flight_notice = ""
    duffel_used = False

    # -----------------------------------------------------
    # FLIGHT SEARCH
    # -----------------------------------------------------

    if not origin_airport or not destination_airport:

        missing = []

        if not origin_airport:
            missing.append(origin)

        if not destination_airport:
            missing.append(destination)

        flight_notice = (
            f"No operational commercial passenger airport "
            f"confirmed for {', '.join(missing)}. "
            "Flights are hidden; use train, bus, or road travel."
        )

    elif dist_km is not None and dist_km < 120:

        flight_notice = (
            f"Short-haul route ({dist_km} km). "
            "Commercial flights are not recommended; "
            "consider train, bus, or road travel."
        )

    elif settings.is_duffel_demo_mode:

        flight_notice = (
            f"Airports verified ({origin_airport[0]} -> "
            f"{destination_airport[0]}), but Duffel test "
            "credentials are not configured."
        )

        flights = [{
            "booking_type": "flight",
            "provider": "Google Flights (External Search)",
            "title": (
                f"{origin_airport[0]} "
                f"({origin_airport[1]}) -> "
                f"{destination_airport[0]} "
                f"({destination_airport[1]})"
            ),
            "price": None,
            "price_display": "Check price on provider",
            "currency": currency,
            "duration": "Check provider schedule",
            "duration_minutes": None,
            "departure_window": "Any",
            "data_label": "provider_redirect",
            "external_redirect_url": redirects["flights_google"],
        }]

    else:

        try:

            flights = await _search_duffel_flights(
                origin_iata=origin_airport[0],
                dest_iata=destination_airport[0],
                depart_date=depart_date,
                return_date=return_date or None,
                token=settings.duffel_api_token,
                adults=adults,
            )

            duffel_used = bool(flights)

            for flight in flights:
                flight["external_redirect_url"] = (
                    redirects["flights_google"]
                )

            if not flights:
                flight_notice = (
                    f"Duffel returned no offers for "
                    f"{origin_airport[0]} -> "
                    f"{destination_airport[0]} "
                    f"on {depart_date}."
                )

        except httpx.HTTPStatusError as exc:

            flight_notice = (
                f"Duffel API returned HTTP "
                f"{exc.response.status_code}. "
                "Check credentials and request parameters."
            )

        except httpx.RequestError:

            flight_notice = (
                "Could not connect to Duffel API. "
                "Check internet connectivity and retry."
            )

        except ValueError as exc:

            flight_notice = str(exc)

    # -----------------------------------------------------
    # GROUND TRANSPORT
    # -----------------------------------------------------

    is_india = any(
        key in (origin + destination).lower()
        for key in (
            "patna",
            "muzaffarpur",
            "delhi",
            "mumbai",
            "kolkata",
            "bengaluru",
            "india",
        )
    )

    trains = [{
        "booking_type": "train",
        "provider": (
            "IRCTC Rail"
            if is_india
            else "Trainline / National Rail"
        ),
        "title": f"Rail Search: {origin} -> {destination}",
        "price": None,
        "price_display": "Check price on provider",
        "currency": currency,
        "duration": (
            f"Road ref: {drive_text}"
            if dist_km
            else "Check rail schedule"
        ),
        "duration_minutes": None,
        "departure_window": "Morning / Afternoon / Evening",
        "data_label": "provider_redirect",
        "external_redirect_url": (
            redirects["trains_irctc"]
            if is_india
            else redirects["trains_trainline"]
        ),
    }]

    buses = [{
        "booking_type": "bus",
        "provider": (
            "RedBus" if is_india else "Intercity Coach"
        ),
        "title": f"Bus / Coach: {origin} -> {destination}",
        "price": None,
        "price_display": "Check price on provider",
        "currency": currency,
        "duration": drive_text,
        "duration_minutes": drive_mins,
        "departure_window": "Morning / Afternoon / Evening",
        "data_label": "provider_redirect",
        "external_redirect_url": (
            redirects["buses_redbus"]
            if is_india
            else redirects["trains_trainline"]
        ),
    }]

    road = [{
        "booking_type": "taxi_road",
        "provider": (
            f"Road / Cab ({route.get('source', 'routing')})"
        ),
        "title": (
            f"Drive / Taxi: {origin} -> {destination}"
            + (f" ({dist_km} km)" if dist_km else "")
        ),
        "price": None,
        "price_display": "Check local cab / meter",
        "currency": currency,
        "duration": drive_text,
        "duration_minutes": drive_mins,
        "departure_window": "Flexible",
        "data_label": (
            "live_routing"
            if route.get("source") == "osrm_live_routing"
            else "estimated"
        ),
        "external_redirect_url": redirects["road_google_maps"],
    }]

    # -----------------------------------------------------
    # COMBINE AND FILTER RESULTS
    # -----------------------------------------------------

    combined = flights + trains + buses + road

    filtered = []

    for item in combined:

        if (
            mode_filter
            and mode_filter != "all"
            and item["booking_type"] != mode_filter
        ):
            continue

        if (
            max_price is not None
            and item["price"] is not None
            and item["price"] > max_price
        ):
            continue

        if (
            max_duration_minutes is not None
            and item["duration_minutes"] is not None
            and item["duration_minutes"] > max_duration_minutes
        ):
            continue

        if departure_window and departure_window != "all":

            if (
                departure_window.lower()
                not in item["departure_window"].lower()
                and item["departure_window"] != "Flexible"
            ):
                continue

        filtered.append(item)

    # -----------------------------------------------------
    # FINAL RESPONSE
    # -----------------------------------------------------

    return {
        "mode": (
            "duffel_sandbox"
            if duffel_used
            else "verified_routing_and_redirects"
        ),
        "source": route.get(
            "source", "osrm_live_routing"
        ),
        "last_updated": now_iso,
        "flight_notice": flight_notice,
        "route_distance_km": dist_km,
        "route_duration_text": drive_text,
        "options": filtered,
        "redirects": redirects,
    }
