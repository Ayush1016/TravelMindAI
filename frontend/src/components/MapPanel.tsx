import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import { ExternalLink, Eye, Heart, MapPin, Navigation, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import { ItineraryItem, NearbyPlace, Trip } from '../types';
import { StreetViewModal } from './StreetViewModal';

interface Props {
  trip: Trip;
  onFavoriteAdded?: () => void;
}

export const MapPanel: React.FC<Props> = ({ trip, onFavoriteAdded }) => {
  const [route, setRoute] = useState<any>(null);
  const [itineraryRoute, setItineraryRoute] = useState<any>(null);
  const [routeLoading, setRouteLoading] = useState(false);
  const [routeError, setRouteError] = useState('');
  const [nearbyCat, setNearbyCat] = useState('restaurant');
  const [nearby, setNearby] = useState<NearbyPlace[]>([]);
  const [nearbyMeta, setNearbyMeta] = useState<{ source: string; last_updated: string } | null>(null);
  const [nearbyLoading, setNearbyLoading] = useState(false);

  const [selectedItem, setSelectedItem] = useState<ItineraryItem | null>(null);
  const [svModalOpen, setSvModalOpen] = useState(false);

  const mapContainerRef = useRef<HTMLDivElement>(null);
  const leafletMapRef = useRef<L.Map | null>(null);
  const markersByIdRef = useRef<Record<number, L.Marker>>({});
  const gmapsKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;

  const verifiedPins = useMemo(
    () =>
      trip.itinerary_items.filter(
        (i) => i.is_verified_location && i.latitude !== null && i.longitude !== null
      ),
    [trip.itinerary_items]
  );

  const loadRoute = () => {
    setRouteLoading(true);
    setRouteError('');
    api
      .getRoute(trip.origin, trip.destination)
      .then(setRoute)
      .catch((e) => setRouteError(e.message || 'Route lookup failed'))
      .finally(() => setRouteLoading(false));
  };

  const loadNearby = (cat: string) => {
    setNearbyLoading(true);
    api
      .getNearby(trip.destination, cat)
      .then((res) => {
        setNearby(res.places || []);
        setNearbyMeta({ source: res.source, last_updated: res.last_updated });
      })
      .catch(() => setNearby([]))
      .finally(() => setNearbyLoading(false));
  };

  useEffect(() => {
    loadRoute();
    setSelectedItem(verifiedPins[0] ?? null);
    setSvModalOpen(false);
  }, [trip.id, trip.origin, trip.destination]);

  useEffect(() => {
    if (verifiedPins.length >= 2) {
      const wps: [number, number][] = verifiedPins.map((p) => [p.latitude!, p.longitude!]);
      api.getItineraryRoute(wps).then(setItineraryRoute).catch(() => setItineraryRoute(null));
    } else {
      setItineraryRoute(null);
    }
  }, [verifiedPins]);

  useEffect(() => {
    loadNearby(nearbyCat);
  }, [trip.destination, nearbyCat]);

  const handleSelectActivity = (item: ItineraryItem) => {
    setSelectedItem(item);
    setSvModalOpen(false);
    const marker = markersByIdRef.current[item.id];
    if (marker && leafletMapRef.current) {
      leafletMapRef.current.panTo(marker.getLatLng(), { animate: true });
      marker.openPopup();
    }
  };

  // Render Google Maps JS API or Leaflet + OpenStreetMap
  useEffect(() => {
    if (!mapContainerRef.current) return;

    if (gmapsKey) {
      const initGMap = () => {
        const g = (window as any).google;
        if (!g?.maps || !mapContainerRef.current) return;
        const center = route?.destination_coords || { lat: 48.8566, lng: 2.3522 };
        const map = new g.maps.Map(mapContainerRef.current, { center, zoom: 12 });
        const bounds = new g.maps.LatLngBounds();
        verifiedPins.forEach((item, idx) => {
          const pos = { lat: item.latitude!, lng: item.longitude! };
          const m = new g.maps.Marker({
            position: pos,
            map,
            label: String(idx + 1),
            title: `${idx + 1}. ${item.title} (${item.location_name})`,
          });
          m.addListener('click', () => handleSelectActivity(item));
          bounds.extend(pos);
        });
        if (itineraryRoute?.geometry?.length > 1) {
          new g.maps.Polyline({
            path: itineraryRoute.geometry.map((pt: [number, number]) => ({ lat: pt[0], lng: pt[1] })),
            geodesic: true,
            strokeColor: '#f43f5e',
            strokeOpacity: 0.9,
            strokeWeight: 3,
            map,
          });
        }
        if (!bounds.isEmpty()) map.fitBounds(bounds);
      };
      if (!document.getElementById('gmaps-script')) {
        const script = document.createElement('script');
        script.id = 'gmaps-script';
        script.src = `https://maps.googleapis.com/maps/api/js?key=${gmapsKey}`;
        script.async = true;
        script.onload = initGMap;
        document.head.appendChild(script);
      } else {
        initGMap();
      }
      return;
    }

    if (leafletMapRef.current) {
      leafletMapRef.current.remove();
      leafletMapRef.current = null;
    }
    markersByIdRef.current = {};

    const map = L.map(mapContainerRef.current, { zoomControl: true }).setView([20, 0], 2);
    leafletMapRef.current = map;

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    const bounds: L.LatLngExpression[] = [];

    if (route?.origin_coords) {
      const o: L.LatLngExpression = [route.origin_coords.lat, route.origin_coords.lng];
      bounds.push(o);
      L.circleMarker(o, { radius: 7, color: '#10b981', fillOpacity: 0.9 })
        .addTo(map)
        .bindPopup(`<b>Origin:</b> ${route.origin}`);
    }

    if (route?.destination_coords) {
      const d: L.LatLngExpression = [route.destination_coords.lat, route.destination_coords.lng];
      bounds.push(d);
      L.circleMarker(d, { radius: 7, color: '#6366f1', fillOpacity: 0.9 })
        .addTo(map)
        .bindPopup(`<b>Destination:</b> ${route.destination}`);
    }

    if (route?.geometry && route.geometry.length > 1) {
      L.polyline(route.geometry, { color: '#6366f1', weight: 3, opacity: 0.65, dashArray: '6,6' }).addTo(map);
    }

    // Visit-order itinerary route polyline
    if (itineraryRoute?.geometry && itineraryRoute.geometry.length > 1) {
      L.polyline(itineraryRoute.geometry, { color: '#f43f5e', weight: 4, opacity: 0.9 }).addTo(map);
      bounds.push(...itineraryRoute.geometry);
    }

    // Numbered markers in visit order
    verifiedPins.forEach((pin, idx) => {
      const pos: L.LatLngExpression = [pin.latitude!, pin.longitude!];
      bounds.push(pos);
      const icon = L.divIcon({
        className: 'custom-numbered-pin',
        html: `<div style="background:#e11d48;color:#fff;border:2px solid #fff;border-radius:9999px;width:24px;height:24px;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;box-shadow:0 2px 6px rgba(0,0,0,0.4);">${idx + 1}</div>`,
        iconSize: [24, 24],
        iconAnchor: [12, 12],
      });
      const gmUrl = `https://www.google.com/maps/search/?api=1&query=${pin.latitude},${pin.longitude}`;
      const marker = L.marker(pos, { icon })
        .addTo(map)
        .bindPopup(
          `<b>#${idx + 1} Day ${pin.day_number}: ${pin.title}</b><br/>${pin.location_name}<br/><a href="${gmUrl}" target="_blank" rel="noreferrer">Open in Google Maps</a>`
        );
      marker.on('click', () => handleSelectActivity(pin));
      markersByIdRef.current[pin.id] = marker;
    });

    nearby.forEach((n) => {
      const pos: L.LatLngExpression = [n.latitude, n.longitude];
      bounds.push(pos);
      L.circleMarker(pos, { radius: 5, color: '#f59e0b', fillOpacity: 0.85 })
        .addTo(map)
        .bindPopup(`<b>${n.name}</b> (${n.category})<br/>${n.address}`);
    });

    if (bounds.length > 0) {
      map.fitBounds(bounds as L.LatLngBoundsExpression, { padding: [30, 30], maxZoom: 13 });
    }

    return () => {
      map.remove();
      leafletMapRef.current = null;
    };
  }, [gmapsKey, route, itineraryRoute, verifiedPins, nearby]);

  const handleSaveFav = async (p: NearbyPlace) => {
    await api.addFavorite({
      trip_id: trip.id,
      place_type: p.category === 'restaurant' ? 'restaurant' : 'attraction',
      name: p.name,
      address: p.address,
      latitude: p.latitude,
      longitude: p.longitude,
      website: p.website,
      source: p.source,
    });
    onFavoriteAdded?.();
  };

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <Navigation className="w-4 h-4 text-indigo-500" />
          Interactive Map, Visit-Order Routes & Street View
        </h3>
        <span className="text-xs text-slate-500 dark:text-slate-400">
          {gmapsKey ? 'Google Maps Live' : 'Leaflet + OpenStreetMap'}
        </span>
      </div>

      {routeLoading ? (
        <div className="h-10 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
      ) : routeError ? (
        <div className="flex items-center justify-between rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-500">
          <span>{routeError}</span>
          <button type="button" onClick={loadRoute} className="inline-flex items-center gap-1 underline">
            <RefreshCw className="w-3 h-3" /> Retry
          </button>
        </div>
      ) : (
        route && (
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70 p-3 text-xs text-slate-700 dark:text-slate-300 space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-4">
                <span>
                  <strong>Origin → Dest:</strong> {route.origin} → {route.destination}
                </span>
                <span>
                  <strong>Distance:</strong> {route.distance_km !== null ? `${route.distance_km} km` : 'Unavailable'}
                </span>
                <span>
                  <strong>Travel Time:</strong> {route.duration_text}
                </span>
              </div>
              <span className="text-[11px] text-slate-500">
                {route.source} • {new Date(route.last_updated).toLocaleTimeString()}
              </span>
            </div>
            {itineraryRoute && verifiedPins.length >= 2 && (
              <div className="text-[11px] text-rose-600 dark:text-rose-300">
                <strong>Visit-Order Loop ({verifiedPins.length} stops):</strong> {itineraryRoute.distance_km} km •{' '}
                {itineraryRoute.duration_text} ({itineraryRoute.source})
              </div>
            )}
          </div>
        )
      )}

      <div
        ref={mapContainerRef}
        data-testid="interactive-map"
        className="w-full h-80 rounded-xl border border-slate-200 dark:border-slate-800 z-0"
      />

      {/* Synchronized Numbered Stops & Lazy Street View Preview */}
      {verifiedPins.length > 0 && (
        <div className="space-y-3">
          <div className="text-xs font-semibold text-slate-600 dark:text-slate-300">
            Click a numbered stop or marker to view details & Street View ({verifiedPins.length} verified stops):
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {verifiedPins.map((p, idx) => {
              const isSelected = selectedItem?.id === p.id;
              return (
                <div
                  key={p.id}
                  onClick={() => handleSelectActivity(p)}
                  className={`cursor-pointer flex items-center justify-between rounded-lg border px-3 py-2 text-xs transition ${
                    isSelected
                      ? 'border-rose-500 bg-rose-500/10'
                      : 'border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 hover:border-slate-400'
                  }`}
                >
                  <span className="flex items-center gap-2 text-slate-800 dark:text-slate-200 truncate">
                    <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-rose-600 text-white text-[10px] font-bold shrink-0">
                      {idx + 1}
                    </span>
                    <span className="truncate">
                      Day {p.day_number}: {p.title} ({p.location_name})
                    </span>
                  </span>
                  <a
                    href={`https://www.google.com/maps/search/?api=1&query=${p.latitude},${p.longitude}`}
                    target="_blank"
                    rel="noreferrer"
                    onClick={(e) => e.stopPropagation()}
                    className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline shrink-0 ml-2"
                  >
                    Google Maps <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              );
            })}
          </div>

          {selectedItem && selectedItem.latitude !== null && selectedItem.longitude !== null && (
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-4 space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-sm text-slate-900 dark:text-white">
                    {selectedItem.title}
                  </div>
                  <div className="text-slate-500">
                    Day {selectedItem.day_number} • {selectedItem.time_slot} • {selectedItem.location_name} •{' '}
                    {trip.currency} {selectedItem.estimated_cost.toFixed(2)}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setSvModalOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    Preview Street View
                  </button>
                </div>
              </div>
            </div>
          )}

          <StreetViewModal
            target={
              svModalOpen && selectedItem && selectedItem.latitude !== null && selectedItem.longitude !== null
                ? {
                    title: selectedItem.title,
                    location_name: selectedItem.location_name,
                    latitude: selectedItem.latitude,
                    longitude: selectedItem.longitude,
                  }
                : null
            }
            onClose={() => setSvModalOpen(false)}
          />
        </div>
      )}

      {/* Nearby Essentials */}
      <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Nearby Essentials:</span>
            {['restaurant', 'hospital', 'pharmacy', 'atm'].map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setNearbyCat(cat)}
                className={`rounded-lg px-2.5 py-1 text-xs capitalize transition ${
                  nearbyCat === cat
                    ? 'bg-indigo-600 text-white'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
                }`}
              >
                {cat}s
              </button>
            ))}
          </div>
          {nearbyMeta && (
            <span className="text-[11px] text-slate-500">
              {nearbyMeta.source} • {new Date(nearbyMeta.last_updated).toLocaleTimeString()}
            </span>
          )}
        </div>

        {nearbyLoading ? (
          <div className="h-16 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
        ) : nearby.length === 0 ? (
          <p className="text-xs text-slate-500">No nearby {nearbyCat}s returned from OpenStreetMap.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {nearby.slice(0, 6).map((n, i) => (
              <div
                key={i}
                className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-2.5 text-xs space-y-1"
              >
                <div className="flex items-start justify-between gap-1">
                  <span className="font-semibold text-slate-900 dark:text-white truncate">{n.name}</span>
                  <button
                    type="button"
                    onClick={() => handleSaveFav(n)}
                    title="Save to favorites"
                    className="text-slate-400 hover:text-rose-500"
                  >
                    <Heart className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="text-slate-500 truncate">
                  {n.address} ({n.distance_km} km)
                </div>
                <a
                  href={`https://www.google.com/maps/search/?api=1&query=${n.latitude},${n.longitude}`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  Open in Google Maps <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
