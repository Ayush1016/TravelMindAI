import React, { useEffect, useState } from 'react';
import { FileText, Upload } from 'lucide-react';
import { api } from '../api/client';
import { ExtractedDocument } from '../types';

export const DocumentExtractor: React.FC = () => {
  const [docs, setDocs] = useState<ExtractedDocument[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api.listDocuments().then(setDocs).catch(() => {});
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    setUploading(true);
    try {
      const doc = await api.extractDocument(file);
      setDocs((prev) => [doc, ...prev]);
    } catch (err: any) {
      setError(err.message || 'Extraction failed');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <FileText className="w-4 h-4 text-indigo-500" />
          Ticket & Hotel Confirmation PDF Extractor (PyMuPDF)
        </h3>
        <label className="inline-flex items-center gap-2 cursor-pointer rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-semibold text-white">
          <Upload className="w-3.5 h-3.5" />
          {uploading ? 'Extracting...' : 'Upload PDF'}
          <input type="file" accept=".pdf" onChange={handleUpload} className="hidden" />
        </label>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-600 dark:text-rose-300">
          {error}
        </div>
      )}

      {docs.length === 0 ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Upload a flight ticket, train pass, or hotel confirmation PDF to extract PNR, traveler name, date, and amount.
        </p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {docs.map((d) => (
            <div
              key={d.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-4 space-y-1.5 text-xs"
            >
              <div className="flex justify-between font-semibold text-slate-900 dark:text-white">
                <span className="truncate">{d.filename}</span>
                <span className="text-indigo-600 dark:text-indigo-400 uppercase">{d.doc_type}</span>
              </div>
              <div className="text-slate-700 dark:text-slate-300">
                Confirmation: <strong>{d.confirmation_code}</strong>
              </div>
              <div className="text-slate-500 dark:text-slate-400">Traveler/Guest: {d.passenger_or_guest}</div>
              <div className="text-slate-500 dark:text-slate-400">
                Date: {d.travel_date} • Total: {d.total_amount}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
