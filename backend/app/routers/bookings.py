import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Booking, Trip, User
from app.schemas import BookingApprovalAction, BookingOut, BookingRequestCreate


router = APIRouter(prefix="/api/bookings", tags=["bookings"])


@router.get("", response_model=list[BookingOut])
def list_bookings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(Booking)
        .filter(Booking.user_id == current_user.id)
        .order_by(Booking.created_at.desc())
        .all()
    )


@router.post("/request", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def request_booking_approval(
    payload: BookingRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a pending booking that ALWAYS requires Human-in-the-Loop approval before confirmation."""
    if payload.trip_id is not None:
        trip = db.query(Trip).filter(Trip.id == payload.trip_id, Trip.user_id == current_user.id).first()
        if not trip:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")

    booking = Booking(
        user_id=current_user.id,
        trip_id=payload.trip_id,
        booking_type=payload.booking_type,
        provider=payload.provider,
        title=payload.title,
        price=payload.price,
        currency=payload.currency,
        data_label=payload.data_label,
        status="pending_approval",
        external_redirect_url=payload.external_redirect_url,
        reference_code="PENDING-HITL",
        details_json=json.dumps(payload.details),
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking


@router.post("/{booking_id}/approve", response_model=BookingOut)
def approve_or_reject_booking(
    booking_id: int,
    payload: BookingApprovalAction,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    booking = (
        db.query(Booking)
        .filter(Booking.id == booking_id, Booking.user_id == current_user.id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    if booking.status != "pending_approval":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Booking already processed with status '{booking.status}'",
        )

    if payload.approved:
        booking.status = "confirmed_sandbox"
        booking.reference_code = f"SBX-{uuid.uuid4().hex[:8].upper()}"
    else:
        booking.status = "rejected"
        booking.reference_code = "REJECTED"

    details = json.loads(booking.details_json or "{}")
    if payload.confirmation_note:
        details["approval_note"] = payload.confirmation_note
    booking.details_json = json.dumps(details)

    db.commit()
    db.refresh(booking)
    return booking
