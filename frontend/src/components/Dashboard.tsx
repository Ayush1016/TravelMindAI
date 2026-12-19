import React, { useEffect, useState } from 'react';
import {
  ArrowRight,
  Bot,
  Briefcase,
  Calendar,
  Compass,
  ExternalLink,
  Heart,
  LayoutDashboard,
  LogOut,
  Map,
  Menu,
  Moon,
  Plane,
  Settings,
  Sun,
  Trash2,
  Wallet,
  X,
} from 'lucide-react';
import { api, setToken } from '../api/client';
import { Booking, FavoritePlace, TravelOption, Trip, User } from '../types';
import { TripPlanner } from './TripPlanner';
import { ItineraryView } from './ItineraryView';
import { ComparisonPanel } from './ComparisonPanel';
import { MapPanel } from './MapPanel';
import { BudgetGroupPanel } from './BudgetGroupPanel';
import { BookingApprovalModal } from './BookingApprovalModal';
import { DocumentExtractor } from './DocumentExtractor';
import { AICopilotPanel } from './AICopilotPanel';

interface Props {
  user: User;
  onLogout: () => void;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
}

type NavSection = 'dashboard' | 'trips' | 'copilot' | 'saved' | 'budget' | 'settings';
type TripSubTab = 'itinerary' | 'map' | 'compare';

export const Dashboard: React.FC<Props> = ({ user, onLogout, theme, onToggleTheme }) => {
  const [section, setSection] = useState<NavSection>('dashboard');
  const [tripSubTab, setTripSubTab] = useState<TripSubTab>('itinerary');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [trips, setTrips] = useState<Trip[]>([]);
  const [selectedTripId, setSelectedTripId] = useState<number | null>(null);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [favorites, setFavorites] = useState<FavoritePlace[]>([]);
  const [pendingBooking, setPendingBooking] = useState<Booking | null>(null);
  const [health, setHealth] = useState<any>(null);
  const [inviteToken, setInviteToken] = useState<string | null>(() => {
    const params = new URLSearchParams(window.location.search);
    return params.get('invite');
  });
  const [inviteMsg, setInviteMsg] = useState('');

  const loadFavorites = () => {
    api.listFavorites().then(setFavorites).catch(() => {});
  };

  useEffect(() => {
    api.health().then(setHealth).catch(() => {});
    api.listTrips().then((data) => {
      setTrips(data);
      if (data.length > 0) setSelectedTripId(data[0].id);
    });
    api.listBookings().then(setBookings);
    loadFavorites();
  }, []);

  const selectedTrip = trips.find((t) => t.id === selectedTripId) || null;
  const activeTrips = trips.filter((t) => t.status === 'active');
  const confirmedBookings = bookings.filter((b) => b.status === 'confirmed_sandbox');

  const handleTripCreated = (trip: Trip) => {
    setTrips((prev) => [trip, ...prev]);
    setSelectedTripId(trip.id);
    setSection('trips');
    setTripSubTab('itinerary');
  };

  const handleTripUpdated = (updated: Trip) => {
    setTrips((prev) => {
      const exists = prev.some((t) => t.id === updated.id);
      return exists ? prev.map((t) => (t.id === updated.id ? updated : t)) : [updated, ...prev];
    });
    setSelectedTripId(updated.id);
  };

  const handleDeleteTrip = async (tripId: number) => {
    await api.deleteTrip(tripId);
    const next = trips.filter((t) => t.id !== tripId);
    setTrips(next);
    if (selectedTripId === tripId) setSelectedTripId(next[0]?.id ?? null);
  };

  const handleRequestBooking = async (option: TravelOption) => {
    if (option.price === null) return;
    const created = await api.requestBooking({
      trip_id: selectedTrip?.id ?? null,
      booking_type: option.booking_type === 'bus' || option.booking_type === 'taxi_road' ? 'train' : option.booking_type,
      provider: option.provider,
      title: option.title,
      price: option.price,
      currency: option.currency,
      data_label: option.data_label === 'live_sandbox' ? 'live_sandbox' : 'estimated',
      external_redirect_url: option.external_redirect_url,
      details: { duration: option.duration },
    });
    setBookings((prev) => [created, ...prev]);
    setPendingBooking(created);
  };

  const handleBookingDecision = async (bookingId: number, approved: boolean, note: string) => {
    const updated = await api.approveBooking(bookingId, approved, note);
    setBookings((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
  };

  const handleRespondInvite = async (accept: boolean) => {
    if (!inviteToken) return;
    try {
      await api.respondInvitation(inviteToken, accept);
      setInviteMsg(accept ? 'Invitation accepted! Shared trip added.' : 'Invitation declined.');
      setInviteToken(null);
      window.history.replaceState({}, '', '/');
      const data = await api.listTrips();
      setTrips(data);
      if (data.length > 0) setSelectedTripId(data[0].id);
    } catch (err: any) {
      setInviteMsg(err.message || 'Could not process invitation');
    }
  };

  const navItems: { id: NavSection; label: string; icon: any }[] = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'trips', label: 'My Trips', icon: Briefcase },
    { id: 'copilot', label: 'AI Travel Copilot', icon: Bot },
    { id: 'saved', label: 'Saved Places', icon: Heart },
    { id: 'budget', label: 'Budget & Expenses', icon: Wallet },
    { id: 'settings', label: 'Settings', icon: Settings },
  ];

  const selectNav = (id: NavSection) => {
    setSection(id);
    setMobileNavOpen(false);
  };

  return (
    <div className="min-h-screen bg-[#FAF9F6] dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex flex-col lg:flex-row transition-colors">
      {/* Mobile Header */}
      <header className="lg:hidden border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 py-3 flex items-center justify-between sticky top-0 z-30">
        <div className="flex items-center gap-2">
          <Compass className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
          <span className="font-bold text-base">TravelMind AI</span>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label="Toggle theme"
            className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5"
          >
            {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
          <button
            type="button"
            onClick={() => setMobileNavOpen((v) => !v)}
            aria-label="Open navigation"
            className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5"
          >
            {mobileNavOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>
      </header>

      {/* Sidebar Navigation */}
      <aside
        className={`${
          mobileNavOpen ? 'block' : 'hidden'
        } lg:flex lg:w-64 lg:flex-col lg:shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-5 justify-between`}
      >
        <div className="space-y-6">
          <div className="hidden lg:flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-xl bg-slate-900 dark:bg-indigo-600 text-white">
                <Compass className="w-5 h-5" />
              </div>
              <div>
                <div className="font-bold text-base text-slate-900 dark:text-white leading-tight">TravelMind</div>
                <div className="text-[11px] text-slate-500">AI Travel Workspace</div>
              </div>
            </div>
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label="Toggle theme"
              data-testid="theme-toggle"
              className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>

          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = section === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => selectNav(item.id)}
                  className={`w-full flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                    active
                      ? 'bg-slate-900 text-white dark:bg-indigo-600'
                      : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="pt-6 border-t border-slate-200 dark:border-slate-800 space-y-3 mt-6">
          <div className="text-xs">
            <div className="font-semibold text-slate-900 dark:text-white truncate">{user.full_name}</div>
            <div className="text-slate-500 truncate">{user.email}</div>
          </div>
          <button
            type="button"
            onClick={() => {
              setToken(null);
              onLogout();
            }}
            className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-2 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <LogOut className="w-3.5 h-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 px-4 sm:px-8 py-6 max-w-6xl mx-auto w-full space-y-6">
        {inviteToken && (
          <div className="rounded-2xl border border-indigo-500/40 bg-indigo-500/10 p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm font-medium">You have a pending group trip invitation.</div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => handleRespondInvite(true)}
                className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white"
              >
                Accept
              </button>
              <button
                type="button"
                onClick={() => handleRespondInvite(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold"
              >
                Decline
              </button>
            </div>
          </div>
        )}

        {inviteMsg && (
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-700 dark:text-emerald-300">
            {inviteMsg}
          </div>
        )}

        {section === 'dashboard' && (
          <div className="space-y-6">
            {/* Welcome Banner */}
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
                  Welcome back, {user.full_name.split(' ')[0]}
                </h1>
                <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
                  Plan real-destination itineraries, compare live transport, and track trip budgets.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSection('copilot')}
                className="inline-flex items-center gap-2 rounded-xl bg-slate-900 dark:bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:opacity-90 transition"
              >
                <Bot className="w-4 h-4" /> Open AI Travel Copilot
              </button>
            </div>

            {/* Travel Stats */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4">
                <div className="text-xs text-slate-500">Upcoming Trips</div>
                <div className="text-2xl font-bold mt-1">{activeTrips.length}</div>
              </div>
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4">
                <div className="text-xs text-slate-500">Saved Places</div>
                <div className="text-2xl font-bold mt-1">{favorites.length}</div>
              </div>
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4">
                <div className="text-xs text-slate-500">Sandbox Bookings</div>
                <div className="text-2xl font-bold mt-1">{confirmedBookings.length}</div>
              </div>
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4">
                <div className="text-xs text-slate-500">Environment</div>
                <div className="text-sm font-semibold mt-2 text-indigo-600 dark:text-indigo-400">
                  {health ? `${health.ai_mode} • ${health.flights_mode}` : 'Connecting...'}
                </div>
              </div>
            </div>

            {/* Quick Trip Creation */}
            <TripPlanner onTripCreated={handleTripCreated} />

            {/* Recently Planned Trips + Saved Destinations */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold">Upcoming & Recently Planned Trips</h2>
                  {trips.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setSection('trips')}
                      className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                    >
                      Manage all
                    </button>
                  )}
                </div>
                {trips.length === 0 ? (
                  <p className="text-xs text-slate-500">No trips yet. Use the planner above or ask the AI Copilot.</p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {trips.slice(0, 4).map((t) => (
                      <div
                        key={t.id}
                        onClick={() => {
                          setSelectedTripId(t.id);
                          setSection('trips');
                        }}
                        className="cursor-pointer rounded-xl border border-slate-200 dark:border-slate-800 bg-[#FAF9F6] dark:bg-slate-950 p-3.5 hover:border-indigo-400 transition space-y-1.5"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-sm truncate">{t.title}</span>
                          <ArrowRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        </div>
                        <div className="text-xs text-slate-500">
                          {t.start_date} → {t.end_date}
                        </div>
                        <div className="text-xs font-medium text-emerald-600 dark:text-emerald-400">
                          {t.currency} {t.budget} • {t.itinerary_items.length} real stops
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold">Saved Destinations</h2>
                  <button
                    type="button"
                    onClick={() => setSection('saved')}
                    className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                  >
                    View all
                  </button>
                </div>
                {favorites.length === 0 ? (
                  <p className="text-xs text-slate-500">Save attractions or hotels with the heart icon.</p>
                ) : (
                  <div className="space-y-2">
                    {favorites.slice(0, 4).map((f) => (
                      <div
                        key={f.id}
                        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-[#FAF9F6] dark:bg-slate-950 px-3 py-2 text-xs"
                      >
                        <div className="font-semibold truncate">{f.name}</div>
                        <div className="text-slate-500 truncate">{f.address}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {section === 'trips' && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-bold mr-2">My Trips</h1>
                <select
                  value={selectedTripId ?? ''}
                  onChange={(e) => setSelectedTripId(Number(e.target.value))}
                  className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm font-medium"
                >
                  {trips.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title} ({t.start_date})
                    </option>
                  ))}
                </select>
                {selectedTrip && (
                  <button
                    type="button"
                    onClick={() => handleDeleteTrip(selectedTrip.id)}
                    title="Delete selected trip"
                    className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 text-slate-400 hover:text-rose-500"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>

              {selectedTrip && (
                <div className="flex gap-1.5 bg-white dark:bg-slate-900 p-1 rounded-xl border border-slate-200 dark:border-slate-800">
                  {[
                    { id: 'itinerary', label: 'Itinerary', icon: Calendar },
                    { id: 'map', label: 'Map & Nearby', icon: Map },
                    { id: 'compare', label: 'Flights & Hotels', icon: Plane },
                  ].map((tab) => {
                    const Icon = tab.icon;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => setTripSubTab(tab.id as TripSubTab)}
                        className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                          tripSubTab === tab.id
                            ? 'bg-slate-900 text-white dark:bg-indigo-600'
                            : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                        }`}
                      >
                        <Icon className="w-3.5 h-3.5" />
                        {tab.label}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {!selectedTrip ? (
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/50 p-10 text-center space-y-3">
                <p className="text-sm text-slate-500">No trips planned yet.</p>
                <button
                  type="button"
                  onClick={() => setSection('copilot')}
                  className="rounded-xl bg-slate-900 dark:bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Plan with AI Copilot
                </button>
              </div>
            ) : tripSubTab === 'itinerary' ? (
              <ItineraryView trip={selectedTrip} onTripUpdated={handleTripUpdated} onFavoriteAdded={loadFavorites} />
            ) : tripSubTab === 'map' ? (
              <MapPanel trip={selectedTrip} onFavoriteAdded={loadFavorites} />
            ) : (
              <ComparisonPanel trip={selectedTrip} onBookingRequested={handleRequestBooking} onFavoriteAdded={loadFavorites} />
            )}
          </div>
        )}

        {section === 'copilot' && (
          <AICopilotPanel
            activeTrip={selectedTrip}
            onTripUpdatedOrCreated={handleTripUpdated}
            onOpenInTrips={(tid) => {
              setSelectedTripId(tid);
              setSection('trips');
              setTripSubTab('itinerary');
            }}
          />
        )}

        {section === 'saved' && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-6 space-y-4 shadow-sm">
            <h1 className="text-lg font-bold">Saved Places ({favorites.length})</h1>
            {favorites.length === 0 ? (
              <p className="text-xs text-slate-500">
                Save hotels, restaurants, or attractions from your itinerary, map, or hotel search.
              </p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {favorites.map((f) => (
                  <div
                    key={f.id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-[#FAF9F6] dark:bg-slate-950 p-3.5 text-xs flex justify-between items-start gap-2"
                  >
                    <div>
                      <div className="font-semibold text-sm text-slate-900 dark:text-white">{f.name}</div>
                      <div className="text-slate-500 mt-0.5">
                        {f.address} • <span className="capitalize">{f.place_type}</span>
                      </div>
                      {f.latitude && f.longitude && (
                        <a
                          href={`https://www.google.com/maps/search/?api=1&query=${f.latitude},${f.longitude}`}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline mt-1.5"
                        >
                          Open in Google Maps <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deleteFavorite(f.id);
                        loadFavorites();
                      }}
                      className="text-slate-400 hover:text-rose-500"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {section === 'budget' && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h1 className="text-xl font-bold">Budget & Expenses</h1>
              {trips.length > 0 && (
                <select
                  value={selectedTripId ?? ''}
                  onChange={(e) => setSelectedTripId(Number(e.target.value))}
                  className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm font-medium"
                >
                  {trips.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title}
                    </option>
                  ))}
                </select>
              )}
            </div>
            {selectedTrip ? (
              <BudgetGroupPanel trip={selectedTrip} onTripUpdated={handleTripUpdated} />
            ) : (
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/50 p-10 text-center text-sm text-slate-500">
                Create a trip first to manage budget, shared expenses, and invitations.
              </div>
            )}

            {/* Sandbox Booking History */}
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-3">
              <h2 className="text-sm font-bold">Sandbox Booking History ({bookings.length})</h2>
              {bookings.length === 0 ? (
                <p className="text-xs text-slate-500">No booking requests yet.</p>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {bookings.map((b) => (
                    <div
                      key={b.id}
                      className="rounded-xl border border-slate-200 dark:border-slate-800 bg-[#FAF9F6] dark:bg-slate-950 p-3 text-xs space-y-1"
                    >
                      <div className="font-semibold text-slate-900 dark:text-white">{b.title}</div>
                      <div className="text-slate-600 dark:text-slate-300">
                        {b.currency} {b.price.toFixed(2)} • {b.data_label}
                      </div>
                      <div className="flex justify-between text-slate-500">
                        <span>{b.status}</span>
                        <span className="font-mono">{b.reference_code}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {section === 'settings' && (
          <div className="space-y-5">
            <h1 className="text-xl font-bold">Settings & Utilities</h1>
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-bold">{user.full_name}</div>
                  <div className="text-xs text-slate-500">{user.email}</div>
                </div>
                <button
                  type="button"
                  onClick={onToggleTheme}
                  className="inline-flex items-center gap-2 rounded-xl border border-slate-300 dark:border-slate-700 px-3.5 py-2 text-xs font-semibold"
                >
                  {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
                  Switch to {theme === 'dark' ? 'Light' : 'Dark'} Theme
                </button>
              </div>
              {health && (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs pt-2 border-t border-slate-200 dark:border-slate-800">
                  <div className="rounded-xl bg-[#FAF9F6] dark:bg-slate-950 p-3 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">AI Planner Mode</div>
                    <div className="font-semibold mt-0.5">{health.ai_mode}</div>
                  </div>
                  <div className="rounded-xl bg-[#FAF9F6] dark:bg-slate-950 p-3 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">Flights Provider</div>
                    <div className="font-semibold mt-0.5">{health.flights_mode}</div>
                  </div>
                  <div className="rounded-xl bg-[#FAF9F6] dark:bg-slate-950 p-3 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">Maps & Street View</div>
                    <div className="font-semibold mt-0.5">
                      {import.meta.env.VITE_GOOGLE_MAPS_API_KEY ? 'Google Maps + Leaflet' : 'Leaflet + OSM'}
                    </div>
                  </div>
                </div>
              )}
            </div>
            <DocumentExtractor />
          </div>
        )}
      </main>

      <BookingApprovalModal
        booking={pendingBooking}
        onDecision={handleBookingDecision}
        onClose={() => setPendingBooking(null)}
      />
    </div>
  );
};
