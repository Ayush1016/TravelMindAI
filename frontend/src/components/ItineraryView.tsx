import React, { useEffect, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  Ban,
  Building2,
  Check,
  CheckSquare,
  Clock,
  CloudRain,
  Compass,
  Download,
  ExternalLink,
  Eye,
  Heart,
  Landmark,
  MapPin,
  Pencil,
  Plus,
  RefreshCw,
  Square,
  Trash2,
  Trees,
  Utensils,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { ItineraryItem, Trip } from '../types';
import { StreetViewModal } from './StreetViewModal';

interface Props {
  trip: Trip;
  onTripUpdated: (trip: Trip) => void;
  onFavoriteAdded?: () => void;
}

export const ItineraryView: React.FC<Props> = ({ trip, onTripUpdated, onFavoriteAdded }) => {
  const [replanning, setReplanning] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newLoc, setNewLoc] = useState(trip.destination);
  const [newDay, setNewDay] = useState(1);
  const [newSlot, setNewSlot] = useState<'Morning' | 'Afternoon' | 'Evening'>('Afternoon');
  const [newCost, setNewCost] = useState('25');
  const [actError, setActError] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editForm, setEditForm] = useState<{
    day_number: number;
    time_slot: string;
    title: string;
    location_name: string;
    estimated_cost: number;
  } | null>(null);
  const [newPackItem, setNewPackItem] = useState('');
  const [packLoading, setPackLoading] = useState(false);
  const [showAddActivity, setShowAddActivity] = useState(false);
  const [showPacking, setShowPacking] = useState(false);
  const [collapsedDays, setCollapsedDays] = useState<Record<number, boolean>>({});
  const [draggedItemId, setDraggedItemId] = useState<number | null>(null);
  const [svTarget, setSvTarget] = useState<ItineraryItem | null>(null);

  useEffect(() => {
    setNewLoc(trip.destination);
    setEditingId(null);
    setEditForm(null);
    setActError('');
  }, [trip.id, trip.destination]);

  let weather: any = {};
  try {
    weather = JSON.parse(trip.weather_snapshot || '{}');
  } catch {
    weather = {};
  }

  const reloadTrip = async () => {
    const trips = await api.listTrips();
    const updated = trips.find((t) => t.id === trip.id);
    if (updated) onTripUpdated(updated);
  };

  const handleReplan = async (reason: string, details: string, dayNumber?: number) => {
    setReplanning(true);
    try {
      const updated = await api.replanTrip(trip.id, reason, details, dayNumber);
      onTripUpdated(updated);
    } finally {
      setReplanning(false);
    }
  };

  const handleAddActivity = async (e: React.FormEvent) => {
    e.preventDefault();
    setActError('');
    if (newTitle.trim().length < 2) {
      setActError('Activity title must be at least 2 characters.');
      return;
    }
    if (newDay < 1 || newDay > 30) {
      setActError('Day must be between 1 and 30.');
      return;
    }
    const parsedCost = Number(newCost);
    if (Number.isNaN(parsedCost) || parsedCost < 0) {
      setActError('Estimated cost must be 0 or greater.');
      return;
    }
    try {
      await api.addItineraryItem(trip.id, {
        day_number: newDay,
        time_slot: newSlot,
        title: newTitle.trim(),
        location_name: newLoc.trim() || trip.destination,
        estimated_cost: parsedCost,
        category: 'activity',
      });
      setNewTitle('');
      setNewCost('25');
      await reloadTrip();
    } catch (err: any) {
      setActError(err.message || 'Failed to add activity');
    }
  };

  const startEdit = (item: ItineraryItem) => {
    setEditingId(item.id);
    setEditForm({
      day_number: item.day_number,
      time_slot: item.time_slot,
      title: item.title,
      location_name: item.location_name,
      estimated_cost: item.estimated_cost,
    });
  };

  const handleSaveEdit = async (itemId: number) => {
    if (!editForm) return;
    setActError('');
    if (editForm.title.trim().length < 2) {
      setActError('Activity title must be at least 2 characters.');
      return;
    }
    if (editForm.estimated_cost < 0) {
      setActError('Estimated cost must be 0 or greater.');
      return;
    }
    try {
      await api.updateItineraryItem(trip.id, itemId, editForm);
      setEditingId(null);
      setEditForm(null);
      await reloadTrip();
    } catch (err: any) {
      setActError(err.message || 'Failed to update activity');
    }
  };

  const handleDeleteItem = async (itemId: number) => {
    await api.deleteItineraryItem(trip.id, itemId);
    await reloadTrip();
  };

  const handleMoveItem = async (idx: number, dir: -1 | 1) => {
    const items = [...trip.itinerary_items];
    const target = idx + dir;
    if (target < 0 || target >= items.length) return;
    [items[idx], items[target]] = [items[target], items[idx]];
    await api.reorderItineraryItems(
      trip.id,
      items.map((i) => i.id)
    );
    await reloadTrip();
  };

  const handleDropItem = async (targetId: number) => {
    if (draggedItemId === null || draggedItemId === targetId) return;
    const ids = trip.itinerary_items.map((i) => i.id);
    const fromIdx = ids.indexOf(draggedItemId);
    const toIdx = ids.indexOf(targetId);
    if (fromIdx === -1 || toIdx === -1) return;
    ids.splice(fromIdx, 1);
    ids.splice(toIdx, 0, draggedItemId);
    setDraggedItemId(null);
    await api.reorderItineraryItems(trip.id, ids);
    await reloadTrip();
  };

  const handleTogglePack = async (packId: number) => {
    await api.togglePackingItem(trip.id, packId);
    await reloadTrip();
  };

  const handleDeletePack = async (packId: number) => {
    await api.deletePackingItem(trip.id, packId);
    await reloadTrip();
  };

  const handleGeneratePack = async () => {
    setPackLoading(true);
    try {
      await api.generatePackingChecklist(trip.id);
      await reloadTrip();
    } finally {
      setPackLoading(false);
    }
  };

  const handleAddPack = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPackItem.trim()) return;
    await api.addPackingItem(trip.id, newPackItem.trim());
    setNewPackItem('');
    await reloadTrip();
  };

  const handleCancelTrip = async () => {
    const updated = await api.cancelTrip(trip.id);
    onTripUpdated(updated);
  };

  const days = Array.from(new Set(trip.itinerary_items.map((i) => i.day_number))).sort((a, b) => a - b);
  const plannedTotal = trip.itinerary_items.reduce((sum, i) => sum + i.estimated_cost, 0);

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-lg font-bold text-slate-900 dark:text-white">{trip.title}</h3>
              <span className="rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-xs font-medium text-indigo-600 dark:text-indigo-300">
                {trip.data_source}
              </span>
              {trip.status === 'cancelled' && (
                <span className="rounded-full bg-rose-500/20 px-2.5 py-0.5 text-xs font-semibold text-rose-600 dark:text-rose-300">
                  CANCELLED
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {trip.start_date} to {trip.end_date} • Budget: {trip.currency} {trip.budget} •{' '}
              <strong className={plannedTotal > trip.budget ? 'text-rose-500' : 'text-emerald-600 dark:text-emerald-400'}>
                Planned: {trip.currency} {plannedTotal.toFixed(2)}
              </strong>
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => api.downloadTripPdf(trip.id)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Download className="w-3.5 h-3.5" /> PDF
            </button>
            <button
              type="button"
              disabled={replanning}
              onClick={() => handleReplan('weather_change', 'Heavy rain forecast')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-700 dark:text-amber-300"
            >
              <CloudRain className="w-3.5 h-3.5" /> Replan: Rain
            </button>
            <button
              type="button"
              disabled={replanning}
              onClick={() => handleReplan('flight_delay', 'Arrival delayed by 3 hours')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/30 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-700 dark:text-sky-300"
            >
              <Clock className="w-3.5 h-3.5" /> Replan: Delay
            </button>
            <button
              type="button"
              disabled={replanning}
              onClick={() => handleReplan('budget_cut', 'Reduce trip cost by 15%')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-700 dark:text-emerald-300"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Trim Budget
            </button>
            {trip.status === 'active' && (
              <button
                type="button"
                onClick={handleCancelTrip}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-600 dark:text-rose-300"
              >
                <Ban className="w-3.5 h-3.5" /> Cancel Trip
              </button>
            )}
          </div>
        </div>

        <p className="text-sm text-slate-700 dark:text-slate-300 mb-4">{trip.summary}</p>

        {/* Weather Banner */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70 p-3 mb-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <span className="text-xs font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
              <CloudRain className="w-3.5 h-3.5 text-sky-500" />
              Weather ({weather.source || 'Open-Meteo'} • {weather.data_label || 'unknown'})
            </span>
            <span className="text-[11px] text-slate-500">
              {weather.last_updated ? `Updated: ${new Date(weather.last_updated).toLocaleTimeString()}` : ''}
            </span>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-400 mb-2">{weather.advisory}</p>
          {weather.daily && weather.daily.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
              {weather.daily.slice(0, 7).map((d: any) => (
                <div
                  key={d.date}
                  className={`rounded-lg p-2 text-xs border ${
                    d.is_rain_alert
                      ? 'border-amber-500/30 bg-amber-500/10 text-amber-800 dark:text-amber-200'
                      : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-300'
                  }`}
                >
                  <div className="font-medium">{d.date.slice(5)}</div>
                  <div className="text-[11px] opacity-80 truncate">{d.condition}</div>
                  <div className="mt-1 font-semibold">
                    {d.temp_min_c}°–{d.temp_max_c}°C
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {actError && (
          <div className="mb-3 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-600 dark:text-rose-300">
            {actError}
          </div>
        )}

        {/* Itinerary Items Grouped by Expandable Days */}
        {trip.itinerary_items.length === 0 ? (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-800 dark:text-amber-200">
            No real verified places were returned for this destination. Try regenerating or adding custom activities below.
          </div>
        ) : (
        <div className="space-y-4">
          {days.map((dayNum) => {
            const dayItems = trip.itinerary_items.filter((i) => i.day_number === dayNum);
            const dayCost = dayItems.reduce((sum, i) => sum + i.estimated_cost, 0);
            const isCollapsed = Boolean(collapsedDays[dayNum]);
            return (
              <div key={dayNum} className="rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
                <div className="bg-[#FAF9F6] dark:bg-slate-950 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800">
                  <button
                    type="button"
                    onClick={() => setCollapsedDays((prev) => ({ ...prev, [dayNum]: !prev[dayNum] }))}
                    className="text-left flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-white"
                  >
                    <span>Day {dayNum}</span>
                    <span className="text-xs font-normal text-slate-500">
                      ({dayItems.length} stop{dayItems.length === 1 ? '' : 's'})
                    </span>
                    <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                      • Est. {trip.currency} {dayCost.toFixed(2)}
                    </span>
                    <span className="text-[11px] text-indigo-600 dark:text-indigo-400 ml-1">
                      {isCollapsed ? 'Expand' : 'Collapse'}
                    </span>
                  </button>
                  <button
                    type="button"
                    disabled={replanning}
                    onClick={() => handleReplan('day_regenerate', `Regenerate Day ${dayNum}`, dayNum)}
                    className="rounded-lg border border-slate-300 dark:border-slate-700 px-2.5 py-1 text-[11px] font-medium text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-slate-900"
                  >
                    Regenerate Day {dayNum}
                  </button>
                </div>

                {!isCollapsed && (
                  <div className="p-3 space-y-2.5 bg-white dark:bg-slate-900/40">
                    {dayItems.map((item) => {
                      const idx = trip.itinerary_items.findIndex((x) => x.id === item.id);
                      const catIcon =
                        item.category === 'food' ? (
                          <Utensils className="w-4 h-4 text-amber-500 shrink-0" />
                        ) : item.category === 'activity' ? (
                          <Trees className="w-4 h-4 text-emerald-500 shrink-0" />
                        ) : item.category === 'indoor' ? (
                          <Building2 className="w-4 h-4 text-sky-500 shrink-0" />
                        ) : item.category === 'sightseeing' ? (
                          <Landmark className="w-4 h-4 text-indigo-500 shrink-0" />
                        ) : (
                          <Compass className="w-4 h-4 text-indigo-500 shrink-0" />
                        );

                      return (
                        <div
                          key={item.id}
                          draggable
                          onDragStart={() => setDraggedItemId(item.id)}
                          onDragOver={(e) => e.preventDefault()}
                          onDrop={() => handleDropItem(item.id)}
                          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-[#FAF9F6] dark:bg-slate-950/60 p-4 overflow-hidden cursor-grab active:cursor-grabbing"
                        >
                {editingId === item.id && editForm ? (
                  <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 items-end">
                    <div>
                      <label className="block text-[10px] text-slate-500 mb-0.5">Day</label>
                      <input
                        type="number"
                        min={1}
                        max={30}
                        value={editForm.day_number}
                        onChange={(e) => setEditForm({ ...editForm, day_number: Number(e.target.value) })}
                        className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-xs"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] text-slate-500 mb-0.5">Slot</label>
                      <select
                        value={editForm.time_slot}
                        onChange={(e) => setEditForm({ ...editForm, time_slot: e.target.value })}
                        className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-xs"
                      >
                        <option value="Morning">Morning</option>
                        <option value="Afternoon">Afternoon</option>
                        <option value="Evening">Evening</option>
                      </select>
                    </div>
                    <div className="col-span-2">
                      <label className="block text-[10px] text-slate-500 mb-0.5">Title</label>
                      <input
                        type="text"
                        value={editForm.title}
                        onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
                        className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-xs"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] text-slate-500 mb-0.5">Location</label>
                      <input
                        type="text"
                        value={editForm.location_name}
                        onChange={(e) => setEditForm({ ...editForm, location_name: e.target.value })}
                        className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-xs"
                      />
                    </div>
                    <div className="flex gap-1 items-center">
                      <input
                        type="number"
                        min={0}
                        value={editForm.estimated_cost}
                        onChange={(e) => setEditForm({ ...editForm, estimated_cost: Number(e.target.value) })}
                        className="w-20 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => handleSaveEdit(item.id)}
                        className="p-1.5 rounded bg-emerald-600 text-white"
                        title="Save"
                      >
                        <Check className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="p-1.5 rounded bg-slate-500 text-white"
                        title="Cancel"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex flex-col md:flex-row md:items-start justify-between gap-3">
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-slate-900 dark:bg-indigo-600 text-white text-[10px] font-bold">
                          {idx + 1}
                        </span>
                        <span className="text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                          {item.time_slot}
                        </span>
                        <span className="inline-flex items-center gap-1 rounded bg-slate-200 dark:bg-slate-800 px-2 py-0.5 text-[11px] capitalize text-slate-700 dark:text-slate-300">
                          {catIcon}
                          {item.category}
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 text-[11px] ${
                            item.is_verified_location && item.source
                              ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                              : 'bg-slate-200 dark:bg-slate-800 text-slate-500'
                          }`}
                        >
                          {item.is_verified_location && item.source ? `Verified (${item.source})` : 'Unverified'}
                        </span>
                        {item.estimated_duration_mins > 0 && (
                          <span className="rounded bg-slate-200/70 dark:bg-slate-800 px-2 py-0.5 text-[11px] text-slate-600 dark:text-slate-400">
                            ~{item.estimated_duration_mins} min visit
                          </span>
                        )}
                        {item.travel_time_mins !== null && item.travel_time_mins !== undefined && (
                          <span className="rounded bg-sky-500/10 px-2 py-0.5 text-[11px] text-sky-700 dark:text-sky-300">
                            ~{item.travel_time_mins} min travel from prev
                          </span>
                        )}
                      </div>

                      <div className="text-sm font-bold text-slate-900 dark:text-white break-words">
                        {item.title}
                      </div>

                      {item.description && (
                        <p className="text-xs text-slate-600 dark:text-slate-300 break-words">
                          {item.description}
                        </p>
                      )}

                      <div className="text-xs text-slate-500 dark:text-slate-400 flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span className="inline-flex items-center gap-1 break-words">
                          <MapPin className="w-3 h-3 shrink-0" />
                          {item.address || item.location_name}
                        </span>
                        {item.opening_hours && (
                          <span className="text-slate-600 dark:text-slate-300">
                            Hours: {item.opening_hours}
                          </span>
                        )}
                        {item.best_time && <span>Best time: {item.best_time}</span>}
                        {item.latitude !== null && item.longitude !== null && (
                          <span className="font-mono text-[11px]">
                            ({item.latitude.toFixed(4)}, {item.longitude.toFixed(4)})
                          </span>
                        )}
                        {item.is_verified_location && item.latitude !== null && item.longitude !== null && (
                          <>
                            <a
                              href={`https://www.google.com/maps/search/?api=1&query=${item.latitude},${item.longitude}`}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline font-medium"
                            >
                              Google Maps <ExternalLink className="w-3 h-3" />
                            </a>
                            <button
                              type="button"
                              onClick={() => setSvTarget(item)}
                              className="inline-flex items-center gap-1 text-sky-600 dark:text-sky-400 hover:underline font-medium"
                            >
                              <Eye className="w-3 h-3" /> Street View
                            </button>
                          </>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0 md:flex-col md:items-end justify-between">
                      <div className="text-right">
                        <div className="text-sm font-bold text-emerald-600 dark:text-emerald-400">
                          {trip.currency} {item.estimated_cost.toFixed(2)}
                        </div>
                        <div className="text-[10px] text-slate-400">Estimated cost</div>
                      </div>
                      <div className="flex items-center gap-1 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg px-1.5 py-1">
                        <button
                          type="button"
                          onClick={() => startEdit(item)}
                          title="Edit activity"
                          className="p-1 text-slate-500 hover:text-indigo-500"
                        >
                          <Pencil className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            await api.addFavorite({
                              trip_id: trip.id,
                              place_type: 'attraction',
                              name: item.title,
                              address: item.address || item.location_name,
                              latitude: item.latitude,
                              longitude: item.longitude,
                              source: item.source || 'itinerary',
                            });
                            onFavoriteAdded?.();
                          }}
                          title="Save to favorites"
                          className="p-1 text-slate-500 hover:text-rose-500"
                        >
                          <Heart className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleMoveItem(idx, -1)}
                          title="Move up"
                          className="p-1 text-slate-500 hover:text-slate-900 dark:hover:text-white"
                        >
                          <ArrowUp className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleMoveItem(idx, 1)}
                          title="Move down"
                          className="p-1 text-slate-500 hover:text-slate-900 dark:hover:text-white"
                        >
                          <ArrowDown className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteItem(item.id)}
                          title="Remove activity"
                          className="p-1 text-slate-500 hover:text-rose-500"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
        )}

        {/* Add Activity Toggle + Form */}
        <div className="mt-4 pt-3 border-t border-slate-200 dark:border-slate-800">
          <button
            type="button"
            onClick={() => setShowAddActivity((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Plus className="w-3.5 h-3.5" />
            {showAddActivity ? 'Hide Add Activity' : 'Add Custom Activity'}
          </button>
          {showAddActivity && (
            <form onSubmit={handleAddActivity} className="mt-3 grid grid-cols-2 sm:grid-cols-7 gap-2 items-end">
          <div>
            <label className="block text-[10px] text-slate-500 mb-0.5">Day</label>
            <input
              type="number"
              min={1}
              max={30}
              value={newDay}
              onChange={(e) => setNewDay(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="block text-[10px] text-slate-500 mb-0.5">Time Slot</label>
            <select
              value={newSlot}
              onChange={(e) => setNewSlot(e.target.value as any)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
            >
              <option value="Morning">Morning</option>
              <option value="Afternoon">Afternoon</option>
              <option value="Evening">Evening</option>
            </select>
          </div>
          <div className="col-span-2">
            <label className="block text-[10px] text-slate-500 mb-0.5">Activity Title</label>
            <input
              type="text"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="e.g. Louvre Museum"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="block text-[10px] text-slate-500 mb-0.5">Location</label>
            <input
              type="text"
              value={newLoc}
              onChange={(e) => setNewLoc(e.target.value)}
              placeholder="Location"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="block text-[10px] text-slate-500 mb-0.5">Est. Cost</label>
            <input
              type="number"
              min={0}
              step="0.01"
              value={newCost}
              onChange={(e) => setNewCost(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs"
            />
          </div>
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white"
          >
            <Plus className="w-3.5 h-3.5" /> Add
          </button>
            </form>
          )}
        </div>
      </div>

      {/* Collapsible Packing Checklist */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 space-y-3 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => setShowPacking((v) => !v)}
            className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2"
          >
            Weather-Aware Packing Checklist ({trip.packing_items?.filter((p) => p.packed).length || 0}/
            {trip.packing_items?.length || 0})
            <span className="text-xs font-normal text-indigo-500">{showPacking ? 'Hide' : 'Show'}</span>
          </button>
          {showPacking && (
            <button
              type="button"
              disabled={packLoading}
              onClick={handleGeneratePack}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-3 py-1.5 text-xs font-medium text-indigo-600 dark:text-indigo-300 hover:bg-indigo-500/20"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              {packLoading ? 'Generating...' : 'Generate Weather Checklist'}
            </button>
          )}
        </div>

        {showPacking && (
          <>

        {(trip.packing_items || []).length === 0 ? (
          <p className="text-xs text-slate-500">
            No packing items yet. Click "Generate Weather Checklist" to build a list from destination weather.
          </p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {(trip.packing_items || []).map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-xs"
              >
                <button
                  type="button"
                  onClick={() => handleTogglePack(p.id)}
                  className={`flex items-center gap-2 text-left flex-1 ${
                    p.packed ? 'line-through text-slate-400' : 'text-slate-800 dark:text-slate-200'
                  }`}
                >
                  {p.packed ? (
                    <CheckSquare className="w-4 h-4 text-emerald-500 shrink-0" />
                  ) : (
                    <Square className="w-4 h-4 text-slate-400 shrink-0" />
                  )}
                  <span>{p.item_name}</span>
                </button>
                <div className="flex items-center gap-2 ml-2">
                  <span className="text-[10px] uppercase text-slate-400">{p.category}</span>
                  <button
                    type="button"
                    onClick={() => handleDeletePack(p.id)}
                    className="text-slate-400 hover:text-rose-500"
                    title="Delete packing item"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        <form onSubmit={handleAddPack} className="flex gap-2">
          <input
            type="text"
            value={newPackItem}
            onChange={(e) => setNewPackItem(e.target.value)}
            placeholder="Add custom packing item..."
            className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-1.5 text-xs"
          />
          <button type="submit" className="rounded-lg bg-slate-800 text-white px-3 py-1.5 text-xs font-medium">
            Add
          </button>
        </form>
          </>
        )}
      </div>

      <StreetViewModal
        target={
          svTarget && svTarget.latitude !== null && svTarget.longitude !== null
            ? {
                title: svTarget.title,
                location_name: svTarget.location_name,
                latitude: svTarget.latitude,
                longitude: svTarget.longitude,
              }
            : null
        }
        onClose={() => setSvTarget(null)}
      />
    </div>
  );
};
