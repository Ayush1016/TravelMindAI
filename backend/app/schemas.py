from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


# ---------- Auth ----------
class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Structured LLM Outputs (Pydantic Validated) ----------
class PlannedActivity(BaseModel):
    day_number: int = Field(ge=1, le=30)
    time_slot: Literal["Morning", "Afternoon", "Evening"]
    title: str = Field(min_length=2, max_length=200)
    category: Literal["sightseeing", "food", "transit", "lodging", "activity", "indoor"]
    location_name: str = Field(min_length=2, max_length=200)
    estimated_cost: float = Field(ge=0.0, le=50000.0)
    notes: str = Field(default="", max_length=500)
    is_indoor: bool = False


class StructuredItineraryPlan(BaseModel):
    summary: str = Field(min_length=10, max_length=1000)
    items: list[PlannedActivity] = Field(min_length=1, max_length=60)
    budget_notes: str = Field(default="", max_length=500)


# ---------- Trips & Itinerary ----------
class TripCreateRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    budget: float = Field(gt=0, le=1000000)
    currency: str = Field(default="USD", min_length=3, max_length=10)
    interests: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_dates(self):
        try:
            s = date.fromisoformat(self.start_date)
            e = date.fromisoformat(self.end_date)
        except ValueError as exc:
            raise ValueError("Invalid calendar date") from exc
        if s < date.today():
            raise ValueError("Start date cannot be in the past")
        if e < s:
            raise ValueError("End date must be on or after start date")
        return self


class TripReplanRequest(BaseModel):
    reason: Literal["weather_change", "flight_delay", "train_delay", "budget_cut", "day_regenerate", "custom"]
    details: str = Field(default="", max_length=500)
    day_number: int | None = Field(default=None, ge=1, le=30)


class CopilotChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    trip_id: int | None = None
    origin: str | None = Field(default=None, max_length=120)
    destination: str | None = Field(default=None, max_length=120)
    start_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    budget: float | None = Field(default=None, gt=0, le=1000000)
    currency: str = Field(default="USD", min_length=3, max_length=10)
    travelers: int = Field(default=1, ge=1, le=20)
    interests: list[str] = Field(default_factory=list, max_length=12)


class ItineraryItemCreate(BaseModel):
    day_number: int = Field(ge=1, le=30)
    time_slot: Literal["Morning", "Afternoon", "Evening"] = "Morning"
    title: str = Field(min_length=2, max_length=200)
    category: str = Field(default="activity", max_length=50)
    location_name: str = Field(min_length=2, max_length=200)
    estimated_cost: float = Field(default=0.0, ge=0.0, le=50000.0)
    notes: str = Field(default="", max_length=500)
    is_indoor: bool = False


class ItineraryItemUpdate(BaseModel):
    day_number: int | None = Field(default=None, ge=1, le=30)
    time_slot: str | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    category: str | None = None
    location_name: str | None = Field(default=None, min_length=2, max_length=200)
    estimated_cost: float | None = Field(default=None, ge=0.0, le=50000.0)
    notes: str | None = None
    is_indoor: bool | None = None


class ItineraryReorderRequest(BaseModel):
    item_ids: list[int] = Field(min_length=1)


class ItineraryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    day_number: int
    sort_order: int
    time_slot: str
    title: str
    category: str
    location_name: str
    address: str = ""
    description: str = ""
    opening_hours: str = ""
    estimated_duration_mins: int = 60
    best_time: str = ""
    travel_time_mins: int | None = None
    provider_id: str = ""
    source: str = ""
    latitude: float | None
    longitude: float | None
    is_verified_location: bool
    estimated_cost: float
    notes: str
    is_indoor: bool


class GroupMemberCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(default="", max_length=255)
    share_weight: float = Field(default=1.0, gt=0.0, le=100.0)


class GroupMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int | None
    name: str
    email: str
    share_weight: float


class TripInvitationCreate(BaseModel):
    invitee_email: EmailStr
    invitee_name: str = Field(default="", max_length=120)
    expires_hours: int = Field(default=72, ge=1, le=720)


class TripInvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trip_id: int
    invitee_email: str
    invitee_name: str
    token: str
    status: str
    email_sent: bool
    email_status_message: str
    expires_at: datetime
    created_at: datetime


class ExpenseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(default="misc", max_length=50)
    amount: float = Field(gt=0.0, le=1000000.0)
    paid_by: str = Field(default="You", min_length=1, max_length=120)
    split_among: list[str] = Field(default_factory=list)


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    category: str
    amount: float
    paid_by: str
    split_among: str
    created_at: datetime


class PackingItemCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="general", max_length=60)


class PackingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trip_id: int
    item_name: str
    category: str
    packed: bool


class TripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    title: str
    origin: str
    destination: str
    start_date: str
    end_date: str
    budget: float
    currency: str
    interests: str
    status: str
    data_source: str
    summary: str
    weather_snapshot: str
    created_at: datetime
    itinerary_items: list[ItineraryItemOut] = []
    expenses: list[ExpenseOut] = []
    group_members: list[GroupMemberOut] = []
    invitations: list[TripInvitationOut] = []
    packing_items: list[PackingItemOut] = []


# ---------- Favorites ----------
class FavoritePlaceCreate(BaseModel):
    trip_id: int | None = None
    place_type: Literal["hotel", "attraction", "restaurant"] = "hotel"
    name: str = Field(min_length=1, max_length=200)
    address: str = Field(default="", max_length=300)
    latitude: float | None = None
    longitude: float | None = None
    rating: float | None = None
    website: str = Field(default="", max_length=500)
    source: str = Field(default="openstreetmap", max_length=60)


class FavoritePlaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trip_id: int | None
    place_type: str
    name: str
    address: str
    latitude: float | None
    longitude: float | None
    rating: float | None
    website: str
    source: str
    created_at: datetime


# ---------- Bookings (Human-in-the-Loop) ----------
class BookingRequestCreate(BaseModel):
    trip_id: int | None = None
    booking_type: Literal["flight", "train", "hotel"]
    provider: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=2, max_length=255)
    price: float = Field(gt=0.0, le=1000000.0)
    currency: str = Field(default="USD", min_length=3, max_length=10)
    data_label: Literal["live_sandbox", "estimated", "simulated"] = "simulated"
    external_redirect_url: str = Field(default="", max_length=1000)
    details: dict = Field(default_factory=dict)


class BookingApprovalAction(BaseModel):
    approved: bool
    confirmation_note: str = Field(default="", max_length=300)


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trip_id: int | None
    booking_type: str
    provider: str
    title: str
    price: float
    currency: str
    data_label: str
    status: str
    external_redirect_url: str
    reference_code: str
    details_json: str
    created_at: datetime


# ---------- Documents ----------
class ExtractedDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    doc_type: str
    confirmation_code: str
    passenger_or_guest: str
    travel_date: str
    total_amount: str
    raw_text_preview: str
    extracted_json: str
    created_at: datetime
