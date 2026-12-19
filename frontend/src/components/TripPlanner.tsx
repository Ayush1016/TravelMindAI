import React, { useEffect, useState } from 'react';
import { Sparkles } from 'lucide-react';
import { api } from '../api/client';
import { Trip } from '../types';

interface Props {
  onTripCreated: (trip: Trip) => void;
}

function todayISO(): string {
  const d = new Date();
  const tzOffset = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - tzOffset).toISOString().slice(0, 10);
}

function addDaysISO(base: string, days: number): string {
  const d = new Date(base + 'T00:00:00');
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export const TripPlanner: React.FC<Props> = ({ onTripCreated }) => {
  const today = todayISO();
  const [origin, setOrigin] = useState('London');
  const [destination, setDestination] = useState('Paris');
  const [originSuggestions, setOriginSuggestions] = useState<string[]>([]);
  const [destSuggestions, setDestSuggestions] = useState<string[]>([]);
  const [startDate, setStartDate] = useState(addDaysISO(today, 3));
  const [endDate, setEndDate] = useState(addDaysISO(today, 5));
  const [budget, setBudget] = useState(1200);
  const [currency, setCurrency] = useState('USD');
  const [interests, setInterests] = useState('culture, food, museums');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const t = setTimeout(() => {
      if (origin.trim().length >= 3) {
        api.autocomplete(origin).then((rows) => setOriginSuggestions(rows.map((r) => r.label))).catch(() => {});
      } else {
        setOriginSuggestions([]);
      }
    }, 350);
    return () => clearTimeout(t);
  }, [origin]);

  useEffect(() => {
    const t = setTimeout(() => {
      if (destination.trim().length >= 3) {
        api.autocomplete(destination).then((rows) => setDestSuggestions(rows.map((r) => r.label))).catch(() => {});
      } else {
        setDestSuggestions([]);
      }
    }, 350);
    return () => clearTimeout(t);
  }, [destination]);

  const handlePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (startDate < today) {
      setError('Start date cannot be in the past.');
      return;
    }
    if (endDate < startDate) {
      setError('End date must be on or after start date.');
      return;
    }
    setLoading(true);
    try {
      const trip = await api.planTrip({
        origin,
        destination,
        start_date: startDate,
        end_date: endDate,
        budget: Number(budget),
        currency,
        interests: interests.split(',').map((s) => s.trim()).filter(Boolean),
      });
      onTripCreated(trip);
    } catch (err: any) {
      setError(err.message || 'Failed to plan trip');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form
      onSubmit={handlePlan}
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-4 shadow-sm"
    >
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-indigo-500 dark:text-indigo-400" />
          Plan New Trip (LangGraph Agent)
        </h2>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-600 dark:text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div>
          <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">Origin</label>
          <input
            type="text"
            list="origin-suggestions"
            required
            value={origin}
            onChange={(e) => setOrigin(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm text-slate-900 dark:text-white"
          />
          <datalist id="origin-suggestions">
            {originSuggestions.map((s, i) => (
              <option key={i} value={s} />
            ))}
          </datalist>
        </div>
        <div>
          <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">Destination</label>
          <input
            type="text"
            list="dest-suggestions"
            required
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm text-slate-900 dark:text-white"
          />
          <datalist id="dest-suggestions">
            {destSuggestions.map((s, i) => (
              <option key={i} value={s} />
            ))}
          </datalist>
        </div>
        <div>
          <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">Start Date</label>
          <input
            type="date"
            required
            min={today}
            value={startDate}
            onChange={(e) => {
              setStartDate(e.target.value);
              if (endDate < e.target.value) setEndDate(e.target.value);
            }}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm text-slate-900 dark:text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">End Date</label>
          <input
            type="date"
            required
            min={startDate || today}
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm text-slate-900 dark:text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">Budget ({currency})</label>
          <input
            type="number"
            min={50}
            required
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm text-slate-900 dark:text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">Interests</label>
          <input
            type="text"
            value={interests}
            onChange={(e) => setInterests(e.target.value)}
            placeholder="culture, food"
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm text-slate-900 dark:text-white"
          />
        </div>
      </div>

      <div className="flex items-center justify-between pt-1">
        <select
          value={currency}
          onChange={(e) => setCurrency(e.target.value)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5 text-xs text-slate-700 dark:text-slate-300"
        >
          <option value="USD">USD</option>
          <option value="EUR">EUR</option>
          <option value="GBP">GBP</option>
          <option value="INR">INR</option>
        </select>

        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-5 py-2 text-sm font-semibold text-white transition"
        >
          {loading ? 'Agent Planning...' : 'Generate AI Itinerary'}
        </button>
      </div>
    </form>
  );
};
