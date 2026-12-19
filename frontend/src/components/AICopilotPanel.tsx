import React, { useEffect, useState } from 'react';
import { ArrowRight, Bot, Calendar, MapPin, Send, Sparkles, Users } from 'lucide-react';
import { api } from '../api/client';
import { Trip } from '../types';

interface Props {
  activeTrip: Trip | null;
  onTripUpdatedOrCreated: (trip: Trip) => void;
  onOpenInTrips: (tripId: number) => void;
}

interface ChatMsg {
  role: 'user' | 'assistant';
  text: string;
}

function futureISO(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export const AICopilotPanel: React.FC<Props> = ({
  activeTrip,
  onTripUpdatedOrCreated,
  onOpenInTrips,
}) => {
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: 'assistant',
      text: activeTrip
        ? `Ready to refine "${activeTrip.title}". Ask me to adjust budget, swap restaurants, relax Day 2, or add historical spots.`
        : 'Tell me where you want to go, or fill in the Trip Context panel to generate a real-places itinerary.',
    },
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [suggestedActions, setSuggestedActions] = useState<string[]>([
    'Reduce my trip budget',
    'Add more historical places',
    'Make Day 2 less busy',
    'Replace this restaurant',
    'Add activities suitable for families',
  ]);

  const [origin, setOrigin] = useState(activeTrip?.origin || 'Delhi');
  const [destination, setDestination] = useState(activeTrip?.destination || '');
  const [startDate, setStartDate] = useState(activeTrip?.start_date || futureISO(2));
  const [endDate, setEndDate] = useState(activeTrip?.end_date || futureISO(4));
  const [budget, setBudget] = useState(activeTrip?.budget || 1200);
  const [currency, setCurrency] = useState(activeTrip?.currency || 'USD');
  const [travelers, setTravelers] = useState(activeTrip?.group_members?.length || 1);
  const [interests, setInterests] = useState(activeTrip?.interests || 'culture, food');
  const [refineCurrent, setRefineCurrent] = useState(Boolean(activeTrip));

  useEffect(() => {
    if (activeTrip) {
      setOrigin(activeTrip.origin);
      setDestination(activeTrip.destination);
      setStartDate(activeTrip.start_date);
      setEndDate(activeTrip.end_date);
      setBudget(activeTrip.budget);
      setCurrency(activeTrip.currency);
      setInterests(activeTrip.interests || 'culture, food');
    }
  }, [activeTrip?.id]);

  const sendPrompt = async (text: string) => {
    const clean = text.trim();
    if (!clean || sending) return;
    setMessages((prev) => [...prev, { role: 'user', text: clean }]);
    setInput('');
    setSending(true);
    try {
      const res = await api.copilotChat({
        message: clean,
        trip_id: refineCurrent && activeTrip ? activeTrip.id : null,
        origin,
        destination: destination || undefined,
        start_date: startDate,
        end_date: endDate,
        budget: Number(budget),
        currency,
        travelers: Number(travelers),
        interests: interests.split(',').map((s) => s.trim()).filter(Boolean),
      });
      setMessages((prev) => [...prev, { role: 'assistant', text: res.reply }]);
      if (res.suggested_actions?.length) setSuggestedActions(res.suggested_actions);
      if (res.trip) {
        onTripUpdatedOrCreated(res.trip);
        setRefineCurrent(true);
      }
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: err.message || 'Could not process request.' },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
      {/* AI Chat Panel */}
      <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 flex flex-col h-[620px] shadow-sm">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-400">
              <Bot className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">AI Travel Copilot</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Natural-language planning & in-place itinerary refinement
              </p>
            </div>
          </div>
          {activeTrip && (
            <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={refineCurrent}
                onChange={(e) => setRefineCurrent(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600"
              />
              Refine "{activeTrip.destination}" (no duplicate)
            </label>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-3">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-slate-900 text-white dark:bg-indigo-600'
                    : 'bg-[#FAF9F6] dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200'
                }`}
              >
                {m.text}
              </div>
            </div>
          ))}
          {sending && (
            <div className="flex justify-start">
              <div className="rounded-2xl px-4 py-2.5 text-xs bg-[#FAF9F6] dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-500">
                Thinking & grounding real attractions...
              </div>
            </div>
          )}
        </div>

        {/* Suggested Actions */}
        <div className="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800/80 flex flex-wrap gap-1.5">
          {suggestedActions.map((act) => (
            <button
              key={act}
              type="button"
              disabled={sending}
              onClick={() => sendPrompt(act)}
              className="rounded-full border border-slate-200 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-3 py-1 text-xs text-slate-700 dark:text-slate-300 hover:border-indigo-400 hover:text-indigo-600 transition"
            >
              {act}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendPrompt(input);
          }}
          className="p-4 border-t border-slate-200 dark:border-slate-800 flex gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="e.g. Plan a 3-day trip to Jaipur, or Make Day 2 less busy..."
            className="flex-1 rounded-xl border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-3.5 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 dark:bg-indigo-600 hover:opacity-90 disabled:opacity-50 px-4 py-2.5 text-sm font-semibold text-white transition"
          >
            <Send className="w-4 h-4" /> Send
          </button>
        </form>
      </div>

      {/* Trip Context & Live Preview */}
      <div className="space-y-4">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 space-y-3 shadow-sm">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-indigo-500" />
            Trip Context
          </h3>
          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">Origin</label>
              <input
                type="text"
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-2.5 py-1.5"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">Destination</label>
              <input
                type="text"
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                placeholder="Paris / Patna"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-2.5 py-1.5"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">Start</label>
              <input
                type="date"
                value={startDate}
                min={futureISO(0)}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-2 py-1.5"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">End</label>
              <input
                type="date"
                value={endDate}
                min={startDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-2 py-1.5"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">Budget ({currency})</label>
              <input
                type="number"
                value={budget}
                onChange={(e) => setBudget(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-2.5 py-1.5"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1 flex items-center gap-1">
                <Users className="w-3 h-3" /> Travelers
              </label>
              <input
                type="number"
                min={1}
                max={20}
                value={travelers}
                onChange={(e) => setTravelers(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-2.5 py-1.5"
              />
            </div>
            <div className="col-span-2">
              <label className="block text-[11px] text-slate-500 mb-1">Interests</label>
              <input
                type="text"
                value={interests}
                onChange={(e) => setInterests(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-[#FAF9F6] dark:bg-slate-950 px-2.5 py-1.5"
              />
            </div>
          </div>
        </div>

        {/* Live Itinerary Preview */}
        {activeTrip && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 space-y-3 shadow-sm">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-emerald-500" />
                Live Preview
              </h3>
              <button
                type="button"
                onClick={() => onOpenInTrips(activeTrip.id)}
                className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
              >
                Open Full Trip <ArrowRight className="w-3 h-3" />
              </button>
            </div>
            <div className="text-sm font-bold text-slate-900 dark:text-white">{activeTrip.title}</div>
            <div className="space-y-1.5 max-h-60 overflow-y-auto">
              {activeTrip.itinerary_items.slice(0, 6).map((it) => (
                <div
                  key={it.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 bg-[#FAF9F6] dark:bg-slate-950 px-2.5 py-2 text-xs"
                >
                  <div className="font-semibold text-slate-900 dark:text-white truncate">
                    Day {it.day_number} • {it.title}
                  </div>
                  <div className="text-[11px] text-slate-500 flex items-center gap-1 truncate">
                    <MapPin className="w-3 h-3 shrink-0" /> {it.address || it.location_name}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
