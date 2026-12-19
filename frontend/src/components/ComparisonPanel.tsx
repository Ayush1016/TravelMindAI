import React, { useEffect, useState } from 'react';
import { Bus, Car, ExternalLink, Heart, Hotel, Plane, RefreshCw, Star, Train } from 'lucide-react';
import { api } from '../api/client';
import { ComparisonResponse, HotelListing, HotelsResponse, TravelOption, Trip } from '../types';

interface Props {
  trip: Trip;
  onBookingRequested: (option: TravelOption) => void;
  onFavoriteAdded?: () => void;
}

export const ComparisonPanel: React.FC<Props> = ({ trip, onBookingRequested, onFavoriteAdded }) => {
  const [subTab, setSubTab] = useState<'transport' | 'hotels'>('transport');

  // Transport filters
  const [transportData, setTransportData] = useState<ComparisonResponse | null>(null);
  const [tLoading, setTLoading] = useState(false);
  const [tError, setTError] = useState('');
  const [modeFilter, setModeFilter] = useState('all');
  const [maxDuration, setMaxDuration] = useState('');
  const [depWindow, setDepWindow] = useState('all');

  // Hotel filters
  const [hotelsData, setHotelsData] = useState<HotelsResponse | null>(null);
  const [hLoading, setHLoading] = useState(false);
  const [hError, setHError] = useState('');
  const [checkin, setCheckin] = useState(trip.start_date);
  const [checkout, setCheckout] = useState(trip.end_date);
  const [guests, setGuests] = useState(2);
  const [rooms, setRooms] = useState(1);
  const [minPrice, setMinPrice] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [minRating, setMinRating] = useState('');
  const [hotelCat, setHotelCat] = useState('all');
  const [amenities, setAmenities] = useState('');
  const [maxDist, setMaxDist] = useState('');
  const [sortBy, setSortBy] = useState('distance');

  const loadTransport = () => {
    setTLoading(true);
    setTError('');
    api
      .compareOptions({
        origin: trip.origin,
        destination: trip.destination,
        depart_date: trip.start_date,
        return_date: trip.end_date,
        currency: trip.currency,
        mode: modeFilter,
        max_duration_minutes: maxDuration,
        departure_window: depWindow,
      })
      .then(setTransportData)
      .catch((e) => setTError(e.message || 'Failed to load transport'))
      .finally(() => setTLoading(false));
  };

  const loadHotels = () => {
    setHError('');
    if (checkin && checkout && checkout <= checkin) {
      setHError('Check-out date must be after check-in date.');
      return;
    }
    setHLoading(true);
    api
      .getHotels({
        destination: trip.destination,
        checkin,
        checkout,
        guests,
        rooms,
        min_price: minPrice,
        max_price: maxPrice,
        min_rating: minRating,
        category: hotelCat,
        amenities,
        max_distance_km: maxDist,
        sort_by: sortBy,
      })
      .then(setHotelsData)
      .catch((e) => setHError(e.message || 'Failed to load hotels'))
      .finally(() => setHLoading(false));
  };

  useEffect(() => {
    loadTransport();
  }, [trip.id, modeFilter, maxDuration, depWindow]);

  useEffect(() => {
    if (subTab === 'hotels') loadHotels();
  }, [trip.id, subTab, sortBy, hotelCat]);

  const iconFor = (type: string) => {
    if (type === 'flight') return <Plane className="w-4 h-4 text-sky-500" />;
    if (type === 'train') return <Train className="w-4 h-4 text-emerald-500" />;
    if (type === 'bus') return <Bus className="w-4 h-4 text-amber-500" />;
    return <Car className="w-4 h-4 text-indigo-500" />;
  };

  const handleSaveHotel = async (h: HotelListing) => {
    await api.addFavorite({
      trip_id: trip.id,
      place_type: 'hotel',
      name: h.name,
      address: h.address,
      latitude: h.latitude,
      longitude: h.longitude,
      rating: h.rating,
      website: h.website || h.external_redirect_url,
      source: h.data_label,
    });
    onFavoriteAdded?.();
  };

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setSubTab('transport')}
            className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
              subTab === 'transport'
                ? 'bg-indigo-600 text-white'
                : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            Transport Search
          </button>
          <button
            type="button"
            onClick={() => setSubTab('hotels')}
            className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
              subTab === 'hotels'
                ? 'bg-indigo-600 text-white'
                : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            Real Hotel Search
          </button>
        </div>
      </div>

      {subTab === 'transport' ? (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <select
              value={modeFilter}
              onChange={(e) => setModeFilter(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-1.5 text-xs text-slate-900 dark:text-white"
            >
              <option value="all">All Modes</option>
              <option value="flight">Flights Only</option>
              <option value="train">Trains Only</option>
              <option value="bus">Buses Only</option>
              <option value="taxi_road">Taxi / Road</option>
            </select>
            <input
              type="number"
              placeholder="Max duration (mins)"
              value={maxDuration}
              onChange={(e) => setMaxDuration(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-1.5 text-xs text-slate-900 dark:text-white"
            />
            <select
              value={depWindow}
              onChange={(e) => setDepWindow(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-1.5 text-xs text-slate-900 dark:text-white"
            >
              <option value="all">Any Departure Time</option>
              <option value="Morning">Morning</option>
              <option value="Afternoon">Afternoon</option>
              <option value="Evening">Evening</option>
            </select>
          </div>

          {tLoading ? (
            <div className="h-28 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
          ) : tError ? (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-500 flex justify-between">
              <span>{tError}</span>
              <button type="button" onClick={loadTransport} className="underline inline-flex items-center gap-1">
                <RefreshCw className="w-3 h-3" /> Retry
              </button>
            </div>
          ) : (
            transportData && (
              <>
                <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-200 flex flex-wrap justify-between gap-2">
                  <span>{transportData.flight_notice}</span>
                  <span className="text-[11px] opacity-80">
                    {transportData.source} • {new Date(transportData.last_updated).toLocaleTimeString()}
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {transportData.options.map((opt, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70 p-4 flex flex-col justify-between gap-3"
                    >
                      <div>
                        <div className="flex items-center justify-between">
                          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 uppercase">
                            {iconFor(opt.booking_type)}
                            {opt.booking_type.replace('_', ' ')}
                          </span>
                          <span className="rounded-full bg-slate-200 dark:bg-slate-800 px-2 py-0.5 text-[11px] text-slate-700 dark:text-slate-300">
                            {opt.data_label}
                          </span>
                        </div>
                        <div className="text-sm font-semibold text-slate-900 dark:text-white mt-2">{opt.title}</div>
                        <div className="text-xs text-slate-500 dark:text-slate-400 space-y-0.5 mt-0.5">
                          <div>
                            {opt.airline || opt.provider} • {opt.duration}
                            {opt.slices?.[0]?.stops !== undefined
                              ? ` • ${opt.slices[0].stops === 0 ? 'Nonstop' : `${opt.slices[0].stops} stop(s)`}`
                              : opt.stops
                              ? ` • ${opt.stops}`
                              : ''}
                          </div>
                          {opt.slices?.[0]?.segments?.[0]?.departure && (
                            <div className="font-mono text-[11px] text-slate-600 dark:text-slate-300">
                              Depart {opt.slices[0].segments[0].departure.slice(11, 16)} → Arrive{' '}
                              {(opt.slices[0].segments[opt.slices[0].segments.length - 1]?.arrival || '').slice(11, 16)}
                              {opt.slices[0].segments[0].flight_number ? ` (${opt.slices[0].segments[0].flight_number})` : ''}
                            </div>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center justify-between pt-2 border-t border-slate-200 dark:border-slate-800">
                        <div className="text-sm font-bold text-slate-900 dark:text-white">{opt.price_display}</div>
                        <div className="flex items-center gap-2">
                          <a
                            href={opt.external_redirect_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 dark:border-slate-700 px-2.5 py-1.5 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-800"
                          >
                            Live Provider <ExternalLink className="w-3 h-3" />
                          </a>
                          {opt.price !== null && (
                            <button
                              type="button"
                              onClick={() => onBookingRequested(opt)}
                              className="rounded-lg bg-slate-900 dark:bg-indigo-600 hover:opacity-90 px-3 py-1.5 text-xs font-semibold text-white"
                            >
                              {opt.booking_type === 'flight' ? 'Select Flight' : 'Request Booking'}
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5">
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Check-in</label>
              <input
                type="date"
                value={checkin}
                min={new Date().toISOString().slice(0, 10)}
                onChange={(e) => setCheckin(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Check-out</label>
              <input
                type="date"
                value={checkout}
                min={checkin || new Date().toISOString().slice(0, 10)}
                onChange={(e) => setCheckout(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Guests</label>
              <input
                type="number"
                min={1}
                max={20}
                value={guests}
                onChange={(e) => setGuests(Math.max(1, Number(e.target.value)))}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Rooms</label>
              <input
                type="number"
                min={1}
                max={10}
                value={rooms}
                onChange={(e) => setRooms(Math.max(1, Number(e.target.value)))}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              />
            </div>
            {hotelsData?.hotels.some((h) => h.price !== null) && (
              <>
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Min Price</label>
                  <input
                    type="number"
                    min={0}
                    placeholder="Any"
                    value={minPrice}
                    onChange={(e) => setMinPrice(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Max Price</label>
                  <input
                    type="number"
                    min={1}
                    placeholder="Any"
                    value={maxPrice}
                    onChange={(e) => setMaxPrice(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
                  />
                </div>
              </>
            )}
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Min Rating</label>
              <input
                type="number"
                step="0.5"
                min={0}
                max={5}
                placeholder="0-5"
                value={minRating}
                onChange={(e) => setMinRating(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Category</label>
              <select
                value={hotelCat}
                onChange={(e) => setHotelCat(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              >
                <option value="all">All Categories</option>
                <option value="hotel">Hotel</option>
                <option value="guest_house">Guest House</option>
                <option value="hostel">Hostel</option>
                <option value="motel">Motel</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Amenities</label>
              <input
                type="text"
                placeholder="wifi,ac"
                value={amenities}
                onChange={(e) => setAmenities(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Max Dist (km)</label>
              <input
                type="number"
                min={0.5}
                step="0.5"
                placeholder="Any"
                value={maxDist}
                onChange={(e) => setMaxDist(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">Sort By</label>
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
              >
                <option value="distance">Distance</option>
                <option value="rating">Rating</option>
                <option value="price">Price</option>
              </select>
            </div>
            <div className="flex items-end">
              <button
                type="button"
                onClick={loadHotels}
                className="w-full rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white"
              >
                Apply Filters
              </button>
            </div>
          </div>

          {hLoading ? (
            <div className="h-32 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
          ) : hError ? (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-500 flex justify-between">
              <span>{hError}</span>
              <button type="button" onClick={loadHotels} className="underline">Retry</button>
            </div>
          ) : (
            hotelsData && (
              <>
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3 text-xs text-slate-600 dark:text-slate-300 flex flex-wrap justify-between gap-2">
                  <span>{hotelsData.notice}</span>
                  <span className="text-[11px] text-slate-500">
                    {hotelsData.source} • {new Date(hotelsData.last_updated).toLocaleTimeString()}
                  </span>
                </div>

                {hotelsData.hotels.length === 0 ? (
                  <p className="text-xs text-slate-500">No hotels matched your filters.</p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {hotelsData.hotels.map((h, i) => (
                      <div
                        key={i}
                        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70 p-4 space-y-2"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
                              <Hotel className="w-4 h-4 text-amber-500 shrink-0" />
                              {h.name}
                            </div>
                            <div className="text-xs text-slate-500">{h.address}</div>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleSaveHotel(h)}
                            className="text-slate-400 hover:text-rose-500"
                            title="Save favorite hotel"
                          >
                            <Heart className="w-4 h-4" />
                          </button>
                        </div>

                        <div className="flex flex-wrap gap-2 text-[11px] text-slate-600 dark:text-slate-400">
                          <span className="rounded bg-slate-200 dark:bg-slate-800 px-2 py-0.5 capitalize">{h.category}</span>
                          {h.distance_km !== null && <span>{h.distance_km} km away</span>}
                          {h.rating !== null && (
                            <span className="inline-flex items-center gap-0.5 text-amber-500 font-medium">
                              <Star className="w-3 h-3 fill-amber-500" /> {h.rating}
                              {h.reviews_count ? ` (${h.reviews_count})` : ''}
                            </span>
                          )}
                          {h.phone && <span>Tel: {h.phone}</span>}
                        </div>

                        <div className="flex items-center justify-between pt-2 border-t border-slate-200 dark:border-slate-800">
                          <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                            {h.price_display}
                          </span>
                          <div className="flex gap-2">
                            {h.website && (
                              <a
                                href={h.website}
                                target="_blank"
                                rel="noreferrer"
                                className="text-xs text-slate-600 dark:text-slate-300 hover:underline"
                              >
                                Website
                              </a>
                            )}
                            <a
                              href={h.external_redirect_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-2.5 py-1 text-xs font-semibold text-white"
                            >
                              Check Provider <ExternalLink className="w-3 h-3" />
                            </a>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )
          )}
        </div>
      )}
    </div>
  );
};
