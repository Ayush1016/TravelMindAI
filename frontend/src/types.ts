export interface User {
  id: number;
  email: string;
  full_name: string;
  created_at: string;
}

export interface ItineraryItem {
  id: number;
  day_number: number;
  sort_order: number;
  time_slot: string;
  title: string;
  category: string;
  location_name: string;
  address: string;
  description: string;
  opening_hours: string;
  estimated_duration_mins: number;
  best_time: string;
  travel_time_mins: number | null;
  provider_id: string;
  source: string;
  latitude: number | null;
  longitude: number | null;
  is_verified_location: boolean;
  estimated_cost: number;
  notes: string;
  is_indoor: boolean;
}

export interface GroupMember {
  id: number;
  user_id: number | null;
  name: string;
  email: string;
  share_weight: number;
}

export interface TripInvitation {
  id: number;
  trip_id: number;
  invitee_email: string;
  invitee_name: string;
  token: string;
  status: 'pending' | 'accepted' | 'rejected' | 'revoked' | 'expired';
  email_sent: boolean;
  email_status_message: string;
  expires_at: string;
  created_at: string;
}

export interface PackingItem {
  id: number;
  trip_id: number;
  item_name: string;
  category: string;
  packed: boolean;
}

export interface Expense {
  id: number;
  title: string;
  category: string;
  amount: number;
  paid_by: string;
  split_among: string;
  created_at: string;
}

export interface Trip {
  id: number;
  user_id: number;
  title: string;
  origin: string;
  destination: string;
  start_date: string;
  end_date: string;
  budget: number;
  currency: string;
  interests: string;
  status: 'active' | 'cancelled';
  data_source: string;
  summary: string;
  weather_snapshot: string;
  created_at: string;
  itinerary_items: ItineraryItem[];
  expenses: Expense[];
  group_members: GroupMember[];
  invitations: TripInvitation[];
  packing_items: PackingItem[];
}

export interface BudgetSummary {
  total_budget: number;
  planned_itinerary_cost: number;
  confirmed_bookings_cost: number;
  actual_spent: number;
  total_committed: number;
  remaining_budget: number;
  utilization_percent: number;
  category_totals: Record<string, number>;
  group_balances: Record<string, number>;
  settlements: { from: string; to: string; amount: number }[];
  recommendations: string[];
}

export interface TravelOption {
  booking_type: 'flight' | 'train' | 'bus' | 'taxi_road';
  provider: string;
  airline?: string;
  title: string;
  departure_time?: string;
  arrival_time?: string;
  stops?: string;
  slices?: {
    origin?: string;
    destination?: string;
    duration?: string;
    stops?: number;
    segments?: {
      airline?: string;
      flight_number?: string;
      departure?: string;
      arrival?: string;
    }[];
  }[];
  price: number | null;
  price_display: string;
  currency: string;
  duration: string;
  duration_minutes: number | null;
  departure_window: string;
  data_label: string;
  external_redirect_url: string;
}

export interface ComparisonResponse {
  mode: string;
  source: string;
  last_updated: string;
  flight_notice: string;
  route_distance_km: number | null;
  route_duration_text: string;
  options: TravelOption[];
  redirects: Record<string, string>;
}

export interface HotelListing {
  name: string;
  address: string;
  phone: string;
  rating: number | null;
  reviews_count: number | null;
  photo_url: string;
  latitude: number | null;
  longitude: number | null;
  website: string;
  category: string;
  amenities: string[];
  distance_km: number | null;
  price: number | null;
  price_display: string;
  currency: string;
  data_label: string;
  external_redirect_url: string;
}

export interface HotelsResponse {
  destination: string;
  source: string;
  last_updated: string;
  notice: string;
  hotels: HotelListing[];
}

export interface NearbyPlace {
  name: string;
  category: string;
  address: string;
  phone: string;
  website: string;
  latitude: number;
  longitude: number;
  distance_km: number;
  source: string;
}

export interface FavoritePlace {
  id: number;
  trip_id: number | null;
  place_type: string;
  name: string;
  address: string;
  latitude: number | null;
  longitude: number | null;
  rating: number | null;
  website: string;
  source: string;
  created_at: string;
}

export interface Booking {
  id: number;
  trip_id: number | null;
  booking_type: string;
  provider: string;
  title: string;
  price: number;
  currency: string;
  data_label: string;
  status: 'pending_approval' | 'confirmed_sandbox' | 'rejected';
  external_redirect_url: string;
  reference_code: string;
  details_json: string;
  created_at: string;
}

export interface ExtractedDocument {
  id: number;
  filename: string;
  doc_type: string;
  confirmation_code: string;
  passenger_or_guest: string;
  travel_date: string;
  total_amount: string;
  raw_text_preview: string;
  extracted_json: string;
  created_at: string;
}
