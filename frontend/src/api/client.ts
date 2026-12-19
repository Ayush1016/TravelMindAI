const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');

export function resolveApiUrl(path: string): string {
  if (
    typeof window !== 'undefined' &&
    window.location.protocol === 'https:' &&
    API_BASE.startsWith('http://')
  ) {
    throw new Error(
      'Blocked insecure HTTP API base URL on an HTTPS page. Leave VITE_API_BASE_URL empty to use CloudFront relative /api routing or configure an HTTPS endpoint.'
    );
  }
  return `${API_BASE}${path}`;
}

export function getToken(): string | null {
  return localStorage.getItem('travelmind_token');
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem('travelmind_token', token);
  else localStorage.removeItem('travelmind_token');
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...((options.headers as Record<string, string>) || {}),
  };
  if (!(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(resolveApiUrl(path), { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    const detail = Array.isArray(err.detail)
      ? err.detail.map((d: any) => d.msg).join(', ')
      : err.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  health: () => request<{ status: string; ai_mode: string; flights_mode: string; weather_mode: string }>('/health'),
  register: (data: { email: string; full_name: string; password: string }) =>
    request<{ access_token: string; user: any }>('/api/auth/register', { method: 'POST', body: JSON.stringify(data) }),
  login: (data: { email: string; password: string }) =>
    request<{ access_token: string; user: any }>('/api/auth/login', { method: 'POST', body: JSON.stringify(data) }),
  me: () => request<any>('/api/auth/me'),

  autocomplete: (q: string) => request<{ label: string; source: string }[]>(`/api/tools/autocomplete?q=${encodeURIComponent(q)}`),

  listTrips: () => request<any[]>('/api/trips'),
  planTrip: (data: {
    origin: string;
    destination: string;
    start_date: string;
    end_date: string;
    budget: number;
    currency: string;
    interests: string[];
  }) => request<any>('/api/trips/plan', { method: 'POST', body: JSON.stringify(data) }),
  replanTrip: (tripId: number, reason: string, details: string, dayNumber?: number) =>
    request<any>(`/api/trips/${tripId}/replan`, {
      method: 'POST',
      body: JSON.stringify({ reason, details, day_number: dayNumber ?? null }),
    }),
  copilotChat: (data: {
    message: string;
    trip_id?: number | null;
    origin?: string;
    destination?: string;
    start_date?: string;
    end_date?: string;
    budget?: number;
    currency?: string;
    travelers?: number;
    interests?: string[];
  }) => request<{ reply: string; trip: any; suggested_actions: string[] }>('/api/trips/copilot', {
    method: 'POST',
    body: JSON.stringify(data),
  }),
  cancelTrip: (tripId: number) => request<any>(`/api/trips/${tripId}/cancel`, { method: 'POST' }),
  deleteTrip: (tripId: number) => request<void>(`/api/trips/${tripId}`, { method: 'DELETE' }),

  addItineraryItem: (tripId: number, data: any) =>
    request<any>(`/api/trips/${tripId}/items`, { method: 'POST', body: JSON.stringify(data) }),
  updateItineraryItem: (tripId: number, itemId: number, data: any) =>
    request<any>(`/api/trips/${tripId}/items/${itemId}`, { method: 'PATCH', body: JSON.stringify(data) }),
  deleteItineraryItem: (tripId: number, itemId: number) =>
    request<void>(`/api/trips/${tripId}/items/${itemId}`, { method: 'DELETE' }),
  reorderItineraryItems: (tripId: number, itemIds: number[]) =>
    request<any[]>(`/api/trips/${tripId}/items/reorder`, {
      method: 'POST',
      body: JSON.stringify({ item_ids: itemIds }),
    }),

  addMember: (tripId: number, data: { name: string; email?: string; share_weight?: number }) =>
    request<any>(`/api/trips/${tripId}/members`, { method: 'POST', body: JSON.stringify(data) }),
  inviteCompanion: (tripId: number, invitee_email: string, invitee_name = '') =>
    request<any>(`/api/trips/${tripId}/invitations`, {
      method: 'POST',
      body: JSON.stringify({ invitee_email, invitee_name }),
    }),
  resendInvitation: (tripId: number, invId: number) =>
    request<any>(`/api/trips/${tripId}/invitations/${invId}/resend`, { method: 'POST' }),
  revokeInvitation: (tripId: number, invId: number) =>
    request<any>(`/api/trips/${tripId}/invitations/${invId}/revoke`, { method: 'POST' }),
  respondInvitation: (token: string, accept: boolean) =>
    request<any>(`/api/trips/invitations/${encodeURIComponent(token)}/respond?accept=${accept}`, {
      method: 'POST',
    }),

  addExpense: (tripId: number, data: { title: string; category: string; amount: number; paid_by: string; split_among: string[] }) =>
    request<any>(`/api/trips/${tripId}/expenses`, { method: 'POST', body: JSON.stringify(data) }),
  getBudget: (tripId: number) => request<any>(`/api/trips/${tripId}/budget`),

  addPackingItem: (tripId: number, item_name: string, category = 'general') =>
    request<any>(`/api/trips/${tripId}/packing`, {
      method: 'POST',
      body: JSON.stringify({ item_name, category }),
    }),
  generatePackingChecklist: (tripId: number) =>
    request<any[]>(`/api/trips/${tripId}/packing/generate`, { method: 'POST' }),
  togglePackingItem: (tripId: number, itemId: number) =>
    request<any>(`/api/trips/${tripId}/packing/${itemId}`, { method: 'PATCH' }),
  deletePackingItem: (tripId: number, itemId: number) =>
    request<void>(`/api/trips/${tripId}/packing/${itemId}`, { method: 'DELETE' }),

  downloadTripPdf: async (tripId: number) => {
    const token = getToken();
    const res = await fetch(resolveApiUrl(`/api/trips/${tripId}/pdf`), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error('Failed to download PDF');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `trip_${tripId}_itinerary.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  },

  compareOptions: (params: {
    origin: string;
    destination: string;
    depart_date: string;
    return_date: string;
    currency: string;
    mode?: string;
    max_price?: string;
    max_duration_minutes?: string;
    departure_window?: string;
  }) => {
    const qs = new URLSearchParams({
      origin: params.origin,
      destination: params.destination,
      depart_date: params.depart_date,
      return_date: params.return_date,
      currency: params.currency,
    });
    if (params.mode && params.mode !== 'all') qs.set('mode', params.mode);
    if (params.max_price) qs.set('max_price', params.max_price);
    if (params.max_duration_minutes) qs.set('max_duration_minutes', params.max_duration_minutes);
    if (params.departure_window && params.departure_window !== 'all') qs.set('departure_window', params.departure_window);
    return request<any>(`/api/tools/compare?${qs.toString()}`);
  },

  getHotels: (params: {
    destination: string;
    checkin?: string;
    checkout?: string;
    guests?: number;
    rooms?: number;
    min_price?: string;
    max_price?: string;
    min_rating?: string;
    category?: string;
    amenities?: string;
    max_distance_km?: string;
    sort_by?: string;
  }) => {
    const qs = new URLSearchParams({ destination: params.destination });
    if (params.checkin) qs.set('checkin', params.checkin);
    if (params.checkout) qs.set('checkout', params.checkout);
    if (params.guests) qs.set('guests', String(params.guests));
    if (params.rooms) qs.set('rooms', String(params.rooms));
    if (params.min_price) qs.set('min_price', params.min_price);
    if (params.max_price) qs.set('max_price', params.max_price);
    if (params.min_rating) qs.set('min_rating', params.min_rating);
    if (params.category && params.category !== 'all') qs.set('category', params.category);
    if (params.amenities) qs.set('amenities', params.amenities);
    if (params.max_distance_km) qs.set('max_distance_km', params.max_distance_km);
    if (params.sort_by) qs.set('sort_by', params.sort_by);
    return request<any>(`/api/tools/hotels?${qs.toString()}`);
  },

  getNearby: (city: string, category: string) =>
    request<any>(`/api/tools/nearby?city=${encodeURIComponent(city)}&category=${encodeURIComponent(category)}`),

  getRoute: (origin: string, destination: string) =>
    request<any>(`/api/tools/route?origin=${encodeURIComponent(origin)}&destination=${encodeURIComponent(destination)}`),

  getItineraryRoute: (waypoints: [number, number][]) =>
    request<any>('/api/tools/itinerary-route', {
      method: 'POST',
      body: JSON.stringify({ waypoints }),
    }),

  checkStreetView: (lat: number, lng: number) =>
    request<any>(`/api/tools/streetview-check?lat=${lat}&lng=${lng}`),

  listFavorites: () => request<any[]>('/api/favorites'),
  addFavorite: (data: any) => request<any>('/api/favorites', { method: 'POST', body: JSON.stringify(data) }),
  deleteFavorite: (favId: number) => request<void>(`/api/favorites/${favId}`, { method: 'DELETE' }),

  listBookings: () => request<any[]>('/api/bookings'),
  requestBooking: (data: any) =>
    request<any>('/api/bookings/request', { method: 'POST', body: JSON.stringify(data) }),
  approveBooking: (bookingId: number, approved: boolean, confirmation_note = '') =>
    request<any>(`/api/bookings/${bookingId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ approved, confirmation_note }),
    }),

  listDocuments: () => request<any[]>('/api/documents'),
  extractDocument: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<any>('/api/documents/extract', { method: 'POST', body: form });
  },
};
