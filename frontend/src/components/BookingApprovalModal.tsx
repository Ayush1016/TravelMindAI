import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, XCircle } from 'lucide-react';
import { Booking } from '../types';

interface Props {
  booking: Booking | null;
  onDecision: (bookingId: number, approved: boolean, note: string) => Promise<void>;
  onClose: () => void;
}

export const BookingApprovalModal: React.FC<Props> = ({ booking, onDecision, onClose }) => {
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (!booking) return null;

  const handle = async (approved: boolean) => {
    setSubmitting(true);
    try {
      await onDecision(booking.id, approved, note);
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-6 shadow-2xl space-y-4">
        <div className="flex items-center gap-2 text-amber-500">
          <AlertTriangle className="w-5 h-5" />
          <h3 className="text-base font-bold text-slate-900 dark:text-white">
            Human-in-the-Loop Booking Approval
          </h3>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-4 space-y-1.5 text-sm">
          <div className="font-semibold text-slate-900 dark:text-white">{booking.title}</div>
          <div className="text-xs text-slate-500 dark:text-slate-400">
            Provider: {booking.provider} • Type: {booking.booking_type}
          </div>
          <div className="text-base font-bold text-emerald-600 dark:text-emerald-400 pt-1">
            {booking.currency} {booking.price.toFixed(2)}{' '}
            <span className="text-xs font-normal text-slate-500">({booking.data_label})</span>
          </div>
        </div>

        <p className="text-xs text-slate-600 dark:text-slate-400">
          Approving creates a <strong>sandbox reservation</strong> only — no real payment is charged.
        </p>

        <input
          type="text"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Optional approval note..."
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-xs text-slate-900 dark:text-white"
        />

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            disabled={submitting}
            onClick={() => handle(false)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs font-semibold text-rose-600 dark:text-rose-300"
          >
            <XCircle className="w-4 h-4" /> Reject
          </button>
          <button
            type="button"
            disabled={submitting}
            onClick={() => handle(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-semibold text-white"
          >
            <CheckCircle2 className="w-4 h-4" /> Approve Sandbox Booking
          </button>
        </div>
      </div>
    </div>
  );
};
