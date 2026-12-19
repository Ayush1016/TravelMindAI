import React, { useEffect, useState } from 'react';
import { ArrowRight, DollarSign, Mail, RefreshCw, Send, Users, XCircle } from 'lucide-react';
import { api } from '../api/client';
import { BudgetSummary, Trip } from '../types';

interface Props {
  trip: Trip;
  onTripUpdated: (trip: Trip) => void;
}

export const BudgetGroupPanel: React.FC<Props> = ({ trip, onTripUpdated }) => {
  const [summary, setSummary] = useState<BudgetSummary | null>(null);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteName, setInviteName] = useState('');
  const [inviteFeedback, setInviteFeedback] = useState('');
  const [expTitle, setExpTitle] = useState('');
  const [expCategory, setExpCategory] = useState('food');
  const [expAmount, setExpAmount] = useState('');
  const [paidBy, setPaidBy] = useState(trip.group_members[0]?.name || 'You');

  const reloadTrip = async () => {
    const trips = await api.listTrips();
    const updated = trips.find((t) => t.id === trip.id);
    if (updated) onTripUpdated(updated);
  };

  useEffect(() => {
    api.getBudget(trip.id).then(setSummary).catch(() => {});
  }, [trip.id, trip.expenses.length, trip.group_members.length]);

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    setInviteFeedback('');
    try {
      const inv = await api.inviteCompanion(trip.id, inviteEmail.trim(), inviteName.trim());
      setInviteFeedback(
        inv.email_sent
          ? `Invitation email sent to ${inv.invitee_email}`
          : `Invitation created (status: ${inv.status}). ${inv.email_status_message}`
      );
      setInviteEmail('');
      setInviteName('');
      await reloadTrip();
    } catch (err: any) {
      setInviteFeedback(err.message || 'Failed to send invitation');
    }
  };

  const handleAddExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!expTitle.trim() || !expAmount) return;
    await api.addExpense(trip.id, {
      title: expTitle.trim(),
      category: expCategory,
      amount: Number(expAmount),
      paid_by: paidBy || 'You',
      split_among: trip.group_members.map((m) => m.name),
    });
    setExpTitle('');
    setExpAmount('');
    await reloadTrip();
  };

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-5 shadow-sm">
      <div className="flex items-center justify-between">
        <h3 className="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <DollarSign className="w-4 h-4 text-emerald-500" />
          Budget, Settlements & Group Invitations
        </h3>
      </div>

      {summary && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3">
              <div className="text-xs text-slate-500">Total Budget</div>
              <div className="text-lg font-bold text-slate-900 dark:text-white">
                {trip.currency} {summary.total_budget}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3">
              <div className="text-xs text-slate-500">Est. Activities</div>
              <div className="text-lg font-bold text-indigo-600 dark:text-indigo-300">
                {trip.currency} {summary.planned_itinerary_cost}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3">
              <div className="text-xs text-slate-500">Sandbox Bookings</div>
              <div className="text-lg font-bold text-sky-600 dark:text-sky-300">
                {trip.currency} {summary.confirmed_bookings_cost ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3">
              <div className="text-xs text-slate-500">Logged Expenses</div>
              <div className="text-lg font-bold text-amber-600 dark:text-amber-300">
                {trip.currency} {summary.actual_spent}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3">
              <div className="text-xs text-slate-500">Remaining</div>
              <div className={`text-lg font-bold ${summary.remaining_budget >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                {trip.currency} {summary.remaining_budget}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-[#FAF9F6] dark:bg-slate-950/60 p-3.5 space-y-2">
            <div className="flex justify-between text-xs font-medium">
              <span>Budget Utilization ({summary.utilization_percent}%)</span>
              <span>
                {trip.currency} {summary.total_committed ?? summary.actual_spent} / {summary.total_budget}
              </span>
            </div>
            <div className="w-full h-2.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all ${
                  summary.utilization_percent > 100
                    ? 'bg-rose-500'
                    : summary.utilization_percent > 85
                    ? 'bg-amber-500'
                    : 'bg-emerald-500'
                }`}
                style={{ width: `${Math.min(100, Math.max(0, summary.utilization_percent))}%` }}
              />
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-300 space-y-1 pt-1">
              {summary.recommendations.map((r, i) => (
                <div key={i}>• {r}</div>
              ))}
            </div>
          </div>
        </>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Email Invitations */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 p-4 space-y-3">
          <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
            <Mail className="w-3.5 h-3.5 text-indigo-500" />
            Invite Companions by Email
          </div>
          <form onSubmit={handleInvite} className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="friend@example.com"
              className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white"
            >
              <Send className="w-3 h-3" /> Invite
            </button>
          </form>

          {inviteFeedback && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-700 dark:text-amber-300">
              {inviteFeedback}
            </div>
          )}

          <div className="space-y-1.5 max-h-40 overflow-y-auto">
            {(trip.invitations || []).map((inv) => (
              <div key={inv.id} className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-slate-800 dark:text-slate-200">{inv.invitee_email}</span>
                  <span className="rounded bg-slate-200 dark:bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase">
                    {inv.status}
                  </span>
                </div>
                <div className="text-[11px] text-slate-500">
                  Email sent: {inv.email_sent ? 'Yes (SMTP)' : 'No'} • Link: <code className="select-all">/?invite={inv.token}</code>
                </div>
                {inv.status === 'pending' && (
                  <div className="flex gap-2 pt-1">
                    <button
                      type="button"
                      onClick={async () => {
                        await api.resendInvitation(trip.id, inv.id);
                        await reloadTrip();
                      }}
                      className="inline-flex items-center gap-1 text-[11px] text-indigo-500 hover:underline"
                    >
                      <RefreshCw className="w-3 h-3" /> Resend
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.revokeInvitation(trip.id, inv.id);
                        await reloadTrip();
                      }}
                      className="inline-flex items-center gap-1 text-[11px] text-rose-500 hover:underline"
                    >
                      <XCircle className="w-3 h-3" /> Revoke
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* Group Balances & Settlements */}
          <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-1.5">
            <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
              <Users className="w-3.5 h-3.5 text-emerald-500" />
              Members ({trip.group_members.length}) & Settlements
            </div>
            {summary &&
              Object.entries(summary.group_balances).map(([name, bal]) => (
                <div key={name} className="flex justify-between text-xs">
                  <span>{name}</span>
                  <span className={bal >= 0 ? 'text-emerald-500' : 'text-rose-500'}>
                    {bal >= 0 ? `owed +${bal.toFixed(2)}` : `owes ${bal.toFixed(2)}`}
                  </span>
                </div>
              ))}
            {summary && summary.settlements.length > 0 && (
              <div className="pt-1 space-y-1">
                {summary.settlements.map((s, idx) => (
                  <div key={idx} className="flex items-center gap-1 text-[11px] text-indigo-600 dark:text-indigo-300">
                    <strong>{s.from}</strong> <ArrowRight className="w-3 h-3" /> <strong>{s.to}</strong>:{' '}
                    {trip.currency} {s.amount.toFixed(2)}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Expenses */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 p-4 space-y-3">
          <div className="text-xs font-semibold text-slate-700 dark:text-slate-300">Log Categorized Expense</div>
          <form onSubmit={handleAddExpense} className="grid grid-cols-2 gap-2">
            <input
              type="text"
              value={expTitle}
              onChange={(e) => setExpTitle(e.target.value)}
              placeholder="Dinner / Taxi / Tickets"
              className="col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs"
            />
            <select
              value={expCategory}
              onChange={(e) => setExpCategory(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 text-xs"
            >
              <option value="food">Food</option>
              <option value="transport">Transport</option>
              <option value="lodging">Lodging</option>
              <option value="tickets">Tickets</option>
              <option value="misc">Misc</option>
            </select>
            <input
              type="number"
              min="1"
              step="0.01"
              value={expAmount}
              onChange={(e) => setExpAmount(e.target.value)}
              placeholder="Amount"
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs"
            />
            <select
              value={paidBy}
              onChange={(e) => setPaidBy(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 text-xs"
            >
              {trip.group_members.map((m) => (
                <option key={m.id} value={m.name}>
                  Paid by: {m.name}
                </option>
              ))}
            </select>
            <button
              type="submit"
              className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-white"
            >
              Add Expense
            </button>
          </form>

          {summary && Object.keys(summary.category_totals).length > 0 && (
            <div className="flex flex-wrap gap-2">
              {Object.entries(summary.category_totals).map(([cat, total]) => (
                <span key={cat} className="rounded bg-slate-200 dark:bg-slate-800 px-2 py-0.5 text-[11px] capitalize">
                  {cat}: {trip.currency} {total.toFixed(2)}
                </span>
              ))}
            </div>
          )}

          <div className="space-y-1 max-h-32 overflow-y-auto">
            {trip.expenses.map((ex) => (
              <div key={ex.id} className="flex justify-between text-xs text-slate-600 dark:text-slate-400">
                <span>
                  [{ex.category}] {ex.title} ({ex.paid_by})
                </span>
                <span className="font-medium text-slate-900 dark:text-slate-200">
                  {trip.currency} {ex.amount.toFixed(2)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
