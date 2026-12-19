from datetime import datetime, timedelta, timezone
import json
import secrets
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.agent.graph import travel_graph
from app.auth import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models import (
    Expense,
    GroupMember,
    ItineraryItem,
    PackingItem,
    Trip,
    TripInvitation,
    User,
)
from app.schemas import (
    CopilotChatRequest,
    ExpenseCreate,
    ExpenseOut,
    GroupMemberCreate,
    GroupMemberOut,
    ItineraryItemCreate,
    ItineraryItemOut,
    ItineraryItemUpdate,
    ItineraryReorderRequest,
    PackingItemCreate,
    PackingItemOut,
    TripCreateRequest,
    TripInvitationCreate,
    TripInvitationOut,
    TripOut,
    TripReplanRequest,
)
from app.services.budget import calculate_budget_summary
from app.services.email_service import send_invitation_email
from app.services.maps import resolve_place
from app.services.packing import generate_packing_list
from app.services.pdf_itinerary import generate_itinerary_pdf
from app.services.places import fetch_real_places


router = APIRouter(prefix="/api/trips", tags=["trips"])


def _get_authorized_trip(db: Session, trip_id: int, user: User, owner_only: bool = False) -> Trip:
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
    if trip.user_id == user.id:
        return trip
    if not owner_only:
        member = (
            db.query(GroupMember)
            .filter(
                GroupMember.trip_id == trip_id,
                or_(GroupMember.user_id == user.id, GroupMember.email == user.email.lower()),
            )
            .first()
        )
        if member:
            return trip
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")


@router.get("", response_model=list[TripOut])
def list_trips(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    shared_trip_ids = [
        m.trip_id
        for m in db.query(GroupMember)
        .filter(
            or_(GroupMember.user_id == current_user.id, GroupMember.email == current_user.email.lower())
        )
        .all()
    ]
    return (
        db.query(Trip)
        .filter(or_(Trip.user_id == current_user.id, Trip.id.in_(shared_trip_ids or [-1])))
        .order_by(Trip.created_at.desc())
        .all()
    )


def _build_itinerary_item(trip_id: int, idx: int, item: dict, default_destination: str) -> ItineraryItem:
    return ItineraryItem(
        trip_id=trip_id,
        day_number=int(item.get("day_number", 1)),
        sort_order=int(item.get("sort_order", idx)),
        time_slot=item.get("time_slot", "Morning"),
        title=item.get("title", "Activity"),
        category=item.get("category", "activity"),
        location_name=item.get("location_name", default_destination),
        address=item.get("address", ""),
        description=item.get("description", ""),
        opening_hours=item.get("opening_hours", ""),
        estimated_duration_mins=int(item.get("estimated_duration_mins", 60)),
        best_time=item.get("best_time", ""),
        travel_time_mins=item.get("travel_time_mins"),
        provider_id=item.get("provider_id", ""),
        source=item.get("source", ""),
        latitude=item.get("latitude"),
        longitude=item.get("longitude"),
        is_verified_location=bool(item.get("is_verified_location", False)),
        estimated_cost=float(item.get("estimated_cost", 0.0)),
        notes=item.get("notes", ""),
        is_indoor=bool(item.get("is_indoor", False)),
    )


def _persist_new_trip(db: Session, current_user: User, payload: TripCreateRequest, result: dict) -> TripOut:
    plan = result.get("plan", {})
    weather_json = json.dumps(result.get("weather_data", {}))
    trip = Trip(
        user_id=current_user.id,
        title=f"{payload.origin} to {payload.destination}",
        origin=payload.origin,
        destination=payload.destination,
        start_date=payload.start_date,
        end_date=payload.end_date,
        budget=payload.budget,
        currency=payload.currency,
        interests=", ".join(payload.interests),
        status="active",
        data_source=result.get("data_source", "demo_mode"),
        summary=plan.get("summary", ""),
        weather_snapshot=weather_json,
    )
    db.add(trip)
    db.flush()

    db.add(
        GroupMember(
            trip_id=trip.id,
            user_id=current_user.id,
            name=current_user.full_name,
            email=current_user.email.lower(),
            share_weight=1.0,
        )
    )

    for idx, item in enumerate(plan.get("items", [])):
        db.add(_build_itinerary_item(trip.id, idx, item, payload.destination))

    for p_item in generate_packing_list(payload.destination, weather_json):
        db.add(
            PackingItem(
                trip_id=trip.id,
                item_name=p_item["item_name"],
                category=p_item["category"],
                packed=False,
            )
        )

    db.commit()
    db.refresh(trip)
    return TripOut.model_validate(trip)


def _copilot_reduce_budget(db: Session, trip_id: int, current_user: User) -> tuple[str, TripOut]:
    trip = _get_authorized_trip(db, trip_id, current_user)
    trip.budget = round(trip.budget * 0.85, 2)
    for it in trip.itinerary_items:
        it.estimated_cost = round(it.estimated_cost * 0.85, 2)
    reply = (
        f"Reduced your trip budget by 15% to {trip.currency} {trip.budget:.2f} and adjusted estimated "
        "activity allocations. Open Transport & Hotels to compare lower-cost rail/bus options."
    )
    db.commit()
    db.refresh(trip)
    return reply, TripOut.model_validate(trip)


def _copilot_trim_day(db: Session, trip_id: int, current_user: User, target_day: int) -> tuple[str, TripOut]:
    trip = _get_authorized_trip(db, trip_id, current_user)
    day_items = [it for it in trip.itinerary_items if it.day_number == target_day]
    if len(day_items) > 2:
        for extra in day_items[2:]:
            db.delete(extra)
        db.commit()
        db.refresh(trip)
        reply = f"Trimmed Day {target_day} to 2 relaxed stops so you have more breathing room."
    else:
        reply = f"Day {target_day} already has {len(day_items)} stop(s), keeping a relaxed pace."
    return reply, TripOut.model_validate(trip)


def _get_trip_food_context(db: Session, trip_id: int, current_user: User) -> dict:
    trip = _get_authorized_trip(db, trip_id, current_user)
    return {
        "destination": trip.destination,
        "existing_names": {it.location_name.lower() for it in trip.itinerary_items},
    }


def _apply_restaurant_replacement(
    db: Session, trip_id: int, current_user: User, places_res: dict
) -> tuple[str, TripOut]:
    trip = _get_authorized_trip(db, trip_id, current_user)
    existing_names = {it.location_name.lower() for it in trip.itinerary_items}
    alt_food = next(
        (
            p
            for p in places_res.get("places", [])
            if p.get("category") == "food" and p["name"].lower() not in existing_names
        ),
        None,
    )
    food_item = next((it for it in trip.itinerary_items if it.category == "food"), None)
    if alt_food and food_item:
        old_name = food_item.title
        food_item.title = alt_food["name"]
        food_item.location_name = alt_food["name"]
        food_item.address = alt_food.get("address", trip.destination)
        food_item.description = alt_food.get("description", "")
        food_item.latitude = alt_food.get("latitude")
        food_item.longitude = alt_food.get("longitude")
        food_item.provider_id = alt_food.get("provider_id", "")
        food_item.source = alt_food.get("source", "")
        db.commit()
        db.refresh(trip)
        reply = f"Replaced '{old_name}' with real local spot '{alt_food['name']}'."
    else:
        reply = "No additional unused restaurants were returned by the places provider for this destination."
    return reply, TripOut.model_validate(trip)


def _prepare_replan_context(
    db: Session,
    trip_id: int,
    current_user: User,
    reason: str,
    copilot_message: str | None = None,
) -> dict:
    trip = _get_authorized_trip(db, trip_id, current_user)
    interests = [i.strip() for i in trip.interests.split(",") if i.strip()]
    if copilot_message is not None:
        msg_lower = copilot_message.lower()
        if ("historic" in msg_lower or "museum" in msg_lower) and "history" not in interests:
            interests.insert(0, "history")
        if ("family" in msg_lower or "kids" in msg_lower) and "family" not in interests:
            interests.insert(0, "family")
        trip.interests = ", ".join(interests)
        db.commit()
    adjusted_budget = trip.budget * 0.85 if reason == "budget_cut" else trip.budget
    return {
        "origin": trip.origin,
        "destination": trip.destination,
        "start_date": trip.start_date,
        "end_date": trip.end_date,
        "budget": adjusted_budget,
        "currency": trip.currency,
        "interests": interests,
    }


def _persist_replan_items(
    db: Session,
    trip_id: int,
    current_user: User,
    result: dict,
    day_number: int | None = None,
) -> TripOut:
    trip = _get_authorized_trip(db, trip_id, current_user)
    plan = result.get("plan", {})
    trip.summary = plan.get("summary", trip.summary)
    trip.data_source = result.get("data_source", trip.data_source)
    trip.weather_snapshot = json.dumps(result.get("weather_data", {}))

    if day_number is not None:
        db.query(ItineraryItem).filter(
            ItineraryItem.trip_id == trip.id,
            ItineraryItem.day_number == day_number,
        ).delete()
    else:
        db.query(ItineraryItem).filter(ItineraryItem.trip_id == trip.id).delete()

    for idx, item in enumerate(plan.get("items", [])):
        if day_number is not None and int(item.get("day_number", 1)) != day_number:
            continue
        db.add(_build_itinerary_item(trip.id, idx, item, trip.destination))

    db.commit()
    db.refresh(trip)
    return TripOut.model_validate(trip)


def _get_authorized_trip_destination(db: Session, trip_id: int, current_user: User) -> str:
    trip = _get_authorized_trip(db, trip_id, current_user)
    return trip.destination


def _insert_itinerary_item(
    db: Session, trip_id: int, current_user: User, payload: ItineraryItemCreate, geo: dict
) -> ItineraryItemOut:
    trip = _get_authorized_trip(db, trip_id, current_user)
    max_order = db.query(ItineraryItem).filter(ItineraryItem.trip_id == trip.id).count()
    item = ItineraryItem(
        trip_id=trip.id,
        day_number=payload.day_number,
        sort_order=max_order,
        time_slot=payload.time_slot,
        title=payload.title.strip(),
        category=payload.category.strip(),
        location_name=payload.location_name.strip(),
        latitude=geo["latitude"],
        longitude=geo["longitude"],
        is_verified_location=bool(geo["is_verified"]),
        estimated_cost=payload.estimated_cost,
        notes=payload.notes.strip(),
        is_indoor=payload.is_indoor,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return ItineraryItemOut.model_validate(item)


def _get_item_update_context(
    db: Session, trip_id: int, item_id: int, current_user: User, payload: ItineraryItemUpdate
) -> dict:
    trip = _get_authorized_trip(db, trip_id, current_user)
    item = (
        db.query(ItineraryItem)
        .filter(ItineraryItem.id == item_id, ItineraryItem.trip_id == trip.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Itinerary item not found")
    needs_geocode = payload.location_name is not None and payload.location_name != item.location_name
    location_query = f"{payload.location_name.strip()}, {trip.destination}" if needs_geocode and payload.location_name else ""
    return {"needs_geocode": needs_geocode, "location_query": location_query}


def _persist_item_update(
    db: Session, trip_id: int, item_id: int, current_user: User, payload: ItineraryItemUpdate, geo: dict | None
) -> ItineraryItemOut:
    trip = _get_authorized_trip(db, trip_id, current_user)
    item = (
        db.query(ItineraryItem)
        .filter(ItineraryItem.id == item_id, ItineraryItem.trip_id == trip.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Itinerary item not found")

    for field in ("day_number", "time_slot", "title", "category", "estimated_cost", "notes", "is_indoor"):
        val = getattr(payload, field)
        if val is not None:
            setattr(item, field, val)

    if payload.location_name is not None and payload.location_name != item.location_name:
        item.location_name = payload.location_name.strip()
        if geo is not None:
            item.latitude = geo["latitude"]
            item.longitude = geo["longitude"]
            item.is_verified_location = bool(geo["is_verified"])

    db.commit()
    db.refresh(item)
    return ItineraryItemOut.model_validate(item)


@router.post("/plan", response_model=TripOut, status_code=status.HTTP_201_CREATED)
async def plan_trip(
    payload: TripCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await travel_graph.ainvoke(
        {
            "origin": payload.origin,
            "destination": payload.destination,
            "start_date": payload.start_date,
            "end_date": payload.end_date,
            "budget": payload.budget,
            "currency": payload.currency,
            "interests": payload.interests,
        }
    )
    return await run_in_threadpool(_persist_new_trip, db, current_user, payload, result)


@router.post("/copilot")
async def copilot_chat(
    payload: CopilotChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Conversational AI Travel Copilot: creates a new trip or refines an existing trip in-place without duplicates."""
    from datetime import date as dt_date, timedelta
    import re as _re

    msg_lower = payload.message.lower()
    suggested_actions = [
        "Reduce my trip budget",
        "Add more historical places",
        "Make Day 2 less busy",
        "Replace this restaurant",
        "Find cheaper transport",
    ]

    # Case 1: Refine existing trip in-place (never duplicate trips)
    if payload.trip_id is not None:
        if "budget" in msg_lower or "cheaper" in msg_lower or "reduce" in msg_lower:
            reply, trip_out = await run_in_threadpool(_copilot_reduce_budget, db, payload.trip_id, current_user)
            return {"reply": reply, "trip": trip_out, "suggested_actions": suggested_actions}

        if "less busy" in msg_lower or "relax" in msg_lower or "fewer" in msg_lower:
            day_match = _re.search(r"day\s*(\d+)", msg_lower)
            target_day = int(day_match.group(1)) if day_match else 2
            reply, trip_out = await run_in_threadpool(_copilot_trim_day, db, payload.trip_id, current_user, target_day)
            return {"reply": reply, "trip": trip_out, "suggested_actions": suggested_actions}

        if "replace" in msg_lower and "restaurant" in msg_lower:
            ctx = await run_in_threadpool(_get_trip_food_context, db, payload.trip_id, current_user)
            places_res = await fetch_real_places(ctx["destination"])
            reply, trip_out = await run_in_threadpool(
                _apply_restaurant_replacement, db, payload.trip_id, current_user, places_res
            )
            return {"reply": reply, "trip": trip_out, "suggested_actions": suggested_actions}

        # Historical / family / weather / general refinement via existing LangGraph workflow
        reason = "weather_change" if "rain" in msg_lower or "weather" in msg_lower else "custom"
        ctx = await run_in_threadpool(
            _prepare_replan_context, db, payload.trip_id, current_user, reason, payload.message
        )

        result = await travel_graph.ainvoke(
            {
                "origin": ctx["origin"],
                "destination": ctx["destination"],
                "start_date": ctx["start_date"],
                "end_date": ctx["end_date"],
                "budget": ctx["budget"],
                "currency": ctx["currency"],
                "interests": ctx["interests"],
                "replan_reason": reason,
                "replan_details": payload.message,
            }
        )
        trip_out = await run_in_threadpool(_persist_replan_items, db, payload.trip_id, current_user, result, None)
        return {
            "reply": f"Updated '{trip_out.title}' in-place based on your request ({len(trip_out.itinerary_items)} real stops).",
            "trip": trip_out,
            "suggested_actions": suggested_actions,
        }

    # Case 2: Plan a new trip from Copilot context + prompt
    dest = (payload.destination or "").strip()
    orig = (payload.origin or "").strip() or "Delhi"
    if not dest:
        m = _re.search(r"\bto\s+([A-Za-z][A-Za-z\s]{1,40})", payload.message, _re.IGNORECASE)
        if m:
            dest = m.group(1).strip().split(" for ")[0].split(" with ")[0].strip()
    if not dest:
        return {
            "reply": "Tell me your destination (or set it in Trip Context on the right) and I will build a real-places itinerary.",
            "trip": None,
            "suggested_actions": ["Plan a 3-day trip to Paris", "Plan a 2-day trip to Patna"],
        }

    today = dt_date.today()
    s_date = payload.start_date or (today + timedelta(days=2)).isoformat()
    e_date = payload.end_date or (today + timedelta(days=4)).isoformat()
    if dt_date.fromisoformat(s_date) < today or dt_date.fromisoformat(e_date) < dt_date.fromisoformat(s_date):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid or past travel dates")

    req = TripCreateRequest(
        origin=orig,
        destination=dest,
        start_date=s_date,
        end_date=e_date,
        budget=payload.budget or 1200.0,
        currency=payload.currency,
        interests=payload.interests or ["culture", "food"],
    )
    created_trip = await plan_trip(req, db=db, current_user=current_user)
    return {
        "reply": f"Planned a {created_trip.title} itinerary for {payload.travelers} traveler(s) with {len(created_trip.itinerary_items)} verified places.",
        "trip": created_trip,
        "suggested_actions": suggested_actions,
    }


@router.get("/{trip_id}", response_model=TripOut)
def get_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _get_authorized_trip(db, trip_id, current_user)


@router.post("/{trip_id}/cancel", response_model=TripOut)
def cancel_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user, owner_only=True)
    trip.status = "cancelled"
    db.commit()
    db.refresh(trip)
    return trip


@router.delete("/{trip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user, owner_only=True)
    db.delete(trip)
    db.commit()


@router.post("/{trip_id}/replan", response_model=TripOut)
async def replan_trip(
    trip_id: int,
    payload: TripReplanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ctx = await run_in_threadpool(_prepare_replan_context, db, trip_id, current_user, payload.reason, None)
    result = await travel_graph.ainvoke(
        {
            "origin": ctx["origin"],
            "destination": ctx["destination"],
            "start_date": ctx["start_date"],
            "end_date": ctx["end_date"],
            "budget": ctx["budget"],
            "currency": ctx["currency"],
            "interests": ctx["interests"],
            "replan_reason": payload.reason,
            "replan_details": payload.details,
            "day_number": payload.day_number,
        }
    )
    return await run_in_threadpool(_persist_replan_items, db, trip_id, current_user, result, payload.day_number)


# ---------- Itinerary Item CRUD & Reordering ----------
@router.post("/{trip_id}/items", response_model=ItineraryItemOut, status_code=status.HTTP_201_CREATED)
async def add_itinerary_item(
    trip_id: int,
    payload: ItineraryItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dest = await run_in_threadpool(_get_authorized_trip_destination, db, trip_id, current_user)
    geo = await resolve_place(f"{payload.location_name}, {dest}")
    return await run_in_threadpool(_insert_itinerary_item, db, trip_id, current_user, payload, geo)


@router.patch("/{trip_id}/items/{item_id}", response_model=ItineraryItemOut)
async def update_itinerary_item(
    trip_id: int,
    item_id: int,
    payload: ItineraryItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ctx = await run_in_threadpool(_get_item_update_context, db, trip_id, item_id, current_user, payload)
    geo = await resolve_place(ctx["location_query"]) if ctx["needs_geocode"] else None
    return await run_in_threadpool(_persist_item_update, db, trip_id, item_id, current_user, payload, geo)


@router.delete("/{trip_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_itinerary_item(
    trip_id: int,
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    item = (
        db.query(ItineraryItem)
        .filter(ItineraryItem.id == item_id, ItineraryItem.trip_id == trip.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Itinerary item not found")
    db.delete(item)
    db.commit()


@router.post("/{trip_id}/items/reorder", response_model=list[ItineraryItemOut])
def reorder_itinerary_items(
    trip_id: int,
    payload: ItineraryReorderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    items_by_id = {
        it.id: it
        for it in db.query(ItineraryItem).filter(ItineraryItem.trip_id == trip.id).all()
    }
    for idx, item_id in enumerate(payload.item_ids):
        if item_id in items_by_id:
            items_by_id[item_id].sort_order = idx
    db.commit()
    return (
        db.query(ItineraryItem)
        .filter(ItineraryItem.trip_id == trip.id)
        .order_by(ItineraryItem.day_number, ItineraryItem.sort_order, ItineraryItem.id)
        .all()
    )


# ---------- Group Members & Email Invitations ----------
@router.post("/{trip_id}/members", response_model=GroupMemberOut, status_code=status.HTTP_201_CREATED)
def add_group_member(
    trip_id: int,
    payload: GroupMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    member = GroupMember(
        trip_id=trip.id,
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        share_weight=payload.share_weight,
    )
    db.add(member)
    db.commit()
    db.refresh(member)
    return member


@router.post("/{trip_id}/invitations", response_model=TripInvitationOut, status_code=status.HTTP_201_CREATED)
def invite_companion(
    trip_id: int,
    payload: TripInvitationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user, owner_only=True)
    token = secrets.token_urlsafe(32)
    settings = get_settings()
    invite_link = f"{settings.app_base_url.rstrip('/')}/?invite={token}"
    email_sent, email_msg = send_invitation_email(
        to_email=payload.invitee_email.lower(),
        trip_title=trip.title,
        inviter_name=current_user.full_name,
        invite_link=invite_link,
    )
    inv = TripInvitation(
        trip_id=trip.id,
        invited_by_user_id=current_user.id,
        invitee_email=payload.invitee_email.lower(),
        invitee_name=payload.invitee_name.strip() or payload.invitee_email.split("@")[0],
        token=token,
        status="pending",
        email_sent=email_sent,
        email_status_message=email_msg[:250],
        expires_at=datetime.now(timezone.utc) + timedelta(hours=payload.expires_hours),
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return inv


@router.post("/{trip_id}/invitations/{inv_id}/resend", response_model=TripInvitationOut)
def resend_invitation(
    trip_id: int,
    inv_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user, owner_only=True)
    inv = (
        db.query(TripInvitation)
        .filter(TripInvitation.id == inv_id, TripInvitation.trip_id == trip.id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if inv.status == "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation already accepted")

    inv.token = secrets.token_urlsafe(32)
    inv.status = "pending"
    inv.expires_at = datetime.now(timezone.utc) + timedelta(hours=72)
    settings = get_settings()
    invite_link = f"{settings.app_base_url.rstrip('/')}/?invite={inv.token}"
    email_sent, email_msg = send_invitation_email(
        to_email=inv.invitee_email,
        trip_title=trip.title,
        inviter_name=current_user.full_name,
        invite_link=invite_link,
    )
    inv.email_sent = email_sent
    inv.email_status_message = email_msg[:250]
    db.commit()
    db.refresh(inv)
    return inv


@router.post("/{trip_id}/invitations/{inv_id}/revoke", response_model=TripInvitationOut)
def revoke_invitation(
    trip_id: int,
    inv_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user, owner_only=True)
    inv = (
        db.query(TripInvitation)
        .filter(TripInvitation.id == inv_id, TripInvitation.trip_id == trip.id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    inv.status = "revoked"
    db.commit()
    db.refresh(inv)
    return inv


@router.post("/invitations/{token}/respond", response_model=TripInvitationOut)
def respond_to_invitation(
    token: str,
    accept: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    inv = db.query(TripInvitation).filter(TripInvitation.token == token).first()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid invitation token")
    if inv.status in {"revoked", "accepted", "rejected"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invitation is already {inv.status}",
        )
    exp = inv.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        inv.status = "expired"
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation has expired")
    if inv.invitee_email.lower() != current_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This invitation was issued for a different email address",
        )

    if accept:
        inv.status = "accepted"
        existing_member = (
            db.query(GroupMember)
            .filter(
                GroupMember.trip_id == inv.trip_id,
                or_(GroupMember.user_id == current_user.id, GroupMember.email == current_user.email.lower()),
            )
            .first()
        )
        if not existing_member:
            db.add(
                GroupMember(
                    trip_id=inv.trip_id,
                    user_id=current_user.id,
                    name=current_user.full_name,
                    email=current_user.email.lower(),
                    share_weight=1.0,
                )
            )
    else:
        inv.status = "rejected"

    db.commit()
    db.refresh(inv)
    return inv


# ---------- Expenses & Budget ----------
@router.post("/{trip_id}/expenses", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def add_expense(
    trip_id: int,
    payload: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    expense = Expense(
        trip_id=trip.id,
        title=payload.title.strip(),
        category=payload.category.strip(),
        amount=payload.amount,
        paid_by=payload.paid_by.strip(),
        split_among=json.dumps(payload.split_among),
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    return expense


@router.get("/{trip_id}/budget")
def get_budget_summary(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    costs = [item.estimated_cost for item in trip.itinerary_items]
    expenses = [
        {"amount": e.amount, "category": e.category, "paid_by": e.paid_by, "split_among": e.split_among}
        for e in trip.expenses
    ]
    confirmed_bookings = [
        {"price": b.price, "booking_type": b.booking_type}
        for b in trip.bookings
        if b.status == "confirmed_sandbox"
    ]
    members = [{"name": m.name, "share_weight": m.share_weight} for m in trip.group_members]
    return calculate_budget_summary(trip.budget, costs, expenses, members, confirmed_bookings)


# ---------- Packing Checklist ----------
@router.post("/{trip_id}/packing/generate", response_model=list[PackingItemOut])
def generate_trip_packing_checklist(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    existing_names = {p.item_name.lower() for p in trip.packing_items}
    for p_item in generate_packing_list(trip.destination, trip.weather_snapshot):
        if p_item["item_name"].lower() not in existing_names:
            db.add(
                PackingItem(
                    trip_id=trip.id,
                    item_name=p_item["item_name"],
                    category=p_item["category"],
                    packed=False,
                )
            )
    db.commit()
    return db.query(PackingItem).filter(PackingItem.trip_id == trip.id).all()


@router.post("/{trip_id}/packing", response_model=PackingItemOut, status_code=status.HTTP_201_CREATED)
def add_packing_item(
    trip_id: int,
    payload: PackingItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    item = PackingItem(trip_id=trip.id, item_name=payload.item_name.strip(), category=payload.category, packed=False)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{trip_id}/packing/{item_id}", response_model=PackingItemOut)
def toggle_packing_item(
    trip_id: int,
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    item = (
        db.query(PackingItem)
        .filter(PackingItem.id == item_id, PackingItem.trip_id == trip.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Packing item not found")
    item.packed = not item.packed
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{trip_id}/packing/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_packing_item(
    trip_id: int,
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    item = (
        db.query(PackingItem)
        .filter(PackingItem.id == item_id, PackingItem.trip_id == trip.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Packing item not found")
    db.delete(item)
    db.commit()


# ---------- Downloadable PDF Itinerary ----------
@router.get("/{trip_id}/pdf")
def download_trip_pdf(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = _get_authorized_trip(db, trip_id, current_user)
    pdf_bytes = generate_itinerary_pdf(trip)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="trip_{trip.id}_itinerary.pdf"'},
    )
