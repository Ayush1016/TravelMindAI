import React, { useEffect, useRef, useState } from 'react';
import { Compass, ExternalLink, Loader2, MapPin, X } from 'lucide-react';
import { api } from '../api/client';

interface StreetViewTarget {
  title: string;
  location_name: string;
  latitude: number;
  longitude: number;
}

interface Props {
  target: StreetViewTarget | null;
  onClose: () => void;
}

function loadGoogleMapsScript(apiKey: string): Promise<any> {
  return new Promise((resolve, reject) => {
    const w = window as any;
    if (w.google?.maps) {
      resolve(w.google);
      return;
    }
    const existing = document.getElementById('gmaps-script');
    if (existing) {
      existing.addEventListener('load', () => resolve(w.google));
      existing.addEventListener('error', reject);
      return;
    }
    const script = document.createElement('script');
    script.id = 'gmaps-script';
    script.src = `https://maps.googleapis.com/maps/api/js?key=${apiKey}`;
    script.async = true;
    script.onload = () => resolve(w.google);
    script.onerror = reject;
    document.head.appendChild(script);
  });
}

export const StreetViewModal: React.FC<Props> = ({ target, onClose }) => {
  const [loading, setLoading] = useState(false);
  const [available, setAvailable] = useState<boolean | null>(null);
  const [reason, setReason] = useState('');
  const panoRef = useRef<HTMLDivElement>(null);
  const gmapsKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;

  useEffect(() => {
    if (!target) return;
    let cancelled = false;
    setLoading(true);
    setAvailable(null);
    setReason('');

    const runCheck = async () => {
      if (gmapsKey) {
        try {
          const g = await loadGoogleMapsScript(gmapsKey);
          if (cancelled) return;
          const svService = new g.maps.StreetViewService();
          svService.getPanorama(
            { location: { lat: target.latitude, lng: target.longitude }, radius: 100 },
            (data: any, status: string) => {
              if (cancelled) return;
              if (status === 'OK' && data?.location?.latLng) {
                setAvailable(true);
              } else {
                setAvailable(false);
                setReason(`No Street View panorama found within 100m (${status}).`);
              }
              setLoading(false);
            }
          );
          return;
        } catch {
          if (cancelled) return;
        }
      }

      try {
        const res = await api.checkStreetView(target.latitude, target.longitude);
        if (cancelled) return;
        setAvailable(Boolean(res.available && gmapsKey));
        setReason(
          res.available && !gmapsKey
            ? 'Street View imagery exists, but VITE_GOOGLE_MAPS_API_KEY is not set for embedded preview. Use the external Street View button below.'
            : res.reason || 'Street View unavailable.'
        );
      } catch (err: any) {
        if (!cancelled) {
          setAvailable(false);
          setReason(err.message || 'Failed to check Street View availability.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    runCheck();
    return () => {
      cancelled = true;
    };
  }, [target, gmapsKey]);

  // Mount interactive StreetViewPanorama only after container is rendered in DOM
  useEffect(() => {
    if (!target || !available || !gmapsKey || !panoRef.current) return;
    const g = (window as any).google;
    if (!g?.maps) return;
    new g.maps.StreetViewPanorama(panoRef.current, {
      position: { lat: target.latitude, lng: target.longitude },
      pov: { heading: 0, pitch: 0 },
      zoom: 1,
    });
  }, [target, available, gmapsKey]);

  if (!target) return null;

  const streetViewUrl = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${target.latitude},${target.longitude}`;
  const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${target.latitude},${target.longitude}`;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5 shadow-2xl space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2 truncate">
              <Compass className="w-4 h-4 text-indigo-500 shrink-0" />
              {target.title}
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-1 mt-0.5">
              <MapPin className="w-3 h-3 shrink-0" />
              {target.location_name} ({target.latitude.toFixed(5)}, {target.longitude.toFixed(5)})
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Street View"
            className="rounded-lg p-1.5 text-slate-400 hover:text-slate-700 dark:hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {loading ? (
          <div className="h-64 flex flex-col items-center justify-center gap-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 text-xs text-slate-500">
            <Loader2 className="w-5 h-5 animate-spin text-indigo-500" />
            Checking Street View panorama availability...
          </div>
        ) : available && gmapsKey ? (
          <div
            ref={panoRef}
            data-testid="streetview-panorama"
            className="w-full h-72 rounded-xl border border-slate-200 dark:border-slate-800"
          />
        ) : (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-800 dark:text-amber-200 space-y-2">
            <div className="font-semibold">Embedded Street View Unavailable</div>
            <p>{reason}</p>
            {!gmapsKey && (
              <p className="text-[11px] opacity-90">
                To enable embedded interactive Street View, add a browser-restricted{' '}
                <code>VITE_GOOGLE_MAPS_API_KEY</code> to <code>.env</code> and restart Vite.
              </p>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <a
            href={mapsUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Open in Google Maps <ExternalLink className="w-3.5 h-3.5" />
          </a>
          <a
            href={streetViewUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-semibold text-white"
          >
            Open Interactive Street View <ExternalLink className="w-3.5 h-3.5" />
          </a>
        </div>
      </div>
    </div>
  );
};
