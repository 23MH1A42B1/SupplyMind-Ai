"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CloudRain, Droplets, MapPin, RefreshCw, Search, Wind } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorBanner,
  Input,
  LoadingState,
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

export default function WeatherPage() {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedLoc, setSelectedLoc] = useState({
    name: "Rotterdam, Netherlands",
    lat: 51.9244,
    lon: 4.4777,
  });
  const [forceRefresh, setForceRefresh] = useState(false);

  const weatherQ = useQuery({
    queryKey: ["weather-location", selectedLoc.lat, selectedLoc.lon, forceRefresh],
    queryFn: () =>
      apiRequest<{
        status: string;
        is_stale: boolean;
        location_name: string;
        last_updated: string | null;
        error_note?: string | null;
        risk_level?: string;
        risk_score?: number;
        risk_reasons?: string[];
        current?: {
          temperature_c: number;
          precipitation_mm: number;
          wind_speed_kmh: number;
          humidity_pct?: number;
          weather_code: number;
          condition_label: string;
        } | null;
        daily_forecast: Array<{
          date: string;
          temp_min_c: number;
          temp_max_c: number;
          precipitation_mm: number;
          precipitation_prob_pct?: number;
          wind_speed_max_kmh: number;
          condition_label: string;
          severe_risk_flag: boolean;
        }>;
      }>(
        `/weather/forecast?lat=${selectedLoc.lat}&lon=${selectedLoc.lon}&location_name=${encodeURIComponent(
          selectedLoc.name
        )}&refresh=${forceRefresh}`
      ),
  });

  const locSearchQ = useQuery({
    queryKey: ["weather-loc-search", searchQuery],
    queryFn: () =>
      apiRequest<{
        results: Array<{
          name: string;
          country: string;
          admin1: string;
          latitude: number;
          longitude: number;
        }>;
      }>(`/weather/locations?query=${encodeURIComponent(searchQuery)}`),
    enabled: searchQuery.trim().length >= 2,
  });

  const shipmentRiskQ = useQuery({
    queryKey: ["weather-shipment-risk"],
    queryFn: () =>
      apiRequest<{
        provider: string;
        evaluated_shipments: number;
        high_risk_count: number;
        shipments: Array<{
          shipment_id: number;
          shipment_code: string;
          origin: string;
          destination: string;
          status: string;
          weather_risk_level: string;
          weather_risk_score: number | null;
          factors: string[];
          is_stale: boolean;
        }>;
      }>("/weather/shipment-risk"),
  });

  const warehousesQ = useQuery({
    queryKey: ["weather-warehouses"],
    queryFn: () =>
      apiRequest<
        Array<{
          warehouse_id: number;
          warehouse_code: string;
          warehouse_name: string;
          status: string;
          is_stale: boolean;
          risk_level?: string;
          current?: { temperature_c: number; condition_label: string; wind_speed_kmh: number; precipitation_mm: number } | null;
        }>
      >("/weather/warehouses"),
  });

  const w = weatherQ.data;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Weather Intelligence (Open-Meteo)
            </h1>
            <p className="text-sm text-slate-500">
              Live external weather observations, 7-day route forecasts, and shipment disruption risk
            </p>
          </div>
          <Button
            variant="outline"
            onClick={() => setForceRefresh((v) => !v)}
          >
            <RefreshCw className="h-4 w-4" /> Refresh Open-Meteo
          </Button>
        </div>

        {/* Location Search */}
        <Card>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search any city or logistics port via Open-Meteo Geocoding..."
                className="pl-9"
              />
            </div>
            <div className="flex flex-wrap gap-2">
              {[
                { name: "Rotterdam, NL", lat: 51.9244, lon: 4.4777 },
                { name: "Singapore, SG", lat: 1.3521, lon: 103.8198 },
                { name: "Chicago, US", lat: 41.8781, lon: -87.6298 },
                { name: "Mumbai, IN", lat: 19.076, lon: 72.8777 },
              ].map((hub) => (
                <button
                  key={hub.name}
                  onClick={() => setSelectedLoc(hub)}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:border-[#6D5AE6] hover:text-[#6D5AE6]"
                >
                  {hub.name}
                </button>
              ))}
            </div>
          </div>

          {locSearchQ.data && locSearchQ.data.results.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {locSearchQ.data.results.map((loc, idx) => (
                <button
                  key={idx}
                  onClick={() => {
                    setSelectedLoc({
                      name: `${loc.name}, ${loc.country}`,
                      lat: loc.latitude,
                      lon: loc.longitude,
                    });
                    setSearchQuery("");
                  }}
                  className="inline-flex items-center gap-1 rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs text-sky-900 hover:bg-sky-100"
                >
                  <MapPin className="h-3 w-3" /> {loc.name}, {loc.admin1 ? `${loc.admin1}, ` : ""}{loc.country}
                </button>
              ))}
            </div>
          )}
        </Card>

        {weatherQ.isLoading ? (
          <LoadingState label="Querying Open-Meteo weather telemetry..." />
        ) : w?.status === "unavailable" ? (
          <ErrorBanner message={w.error_note || "Weather API unavailable."} />
        ) : w ? (
          <>
            {w.is_stale && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
                <strong>Stale Cached Data Indicator:</strong> {w.error_note || "Showing cached observation."} Last updated: {formatDateTime(w.last_updated)}
              </div>
            )}

            {/* Current Summary Cards */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <div className="text-xs text-slate-500">{w.location_name}</div>
                <div className="mt-1 text-3xl font-bold text-slate-900">
                  {w.current?.temperature_c ?? "—"}°C
                </div>
                <div className="mt-1 flex items-center gap-2 text-xs text-slate-600">
                  <span>{w.current?.condition_label}</span>
                  <Badge tone={statusTone(w.status)}>{w.status}</Badge>
                </div>
              </Card>
              <Card>
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Precipitation</span>
                  <Droplets className="h-4 w-4 text-[#0EA5E9]" />
                </div>
                <div className="mt-1 text-3xl font-bold">{w.current?.precipitation_mm ?? 0} mm</div>
                <div className="mt-1 text-xs text-slate-400">Updated {formatDateTime(w.last_updated)}</div>
              </Card>
              <Card>
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Wind Speed</span>
                  <Wind className="h-4 w-4 text-[#6D5AE6]" />
                </div>
                <div className="mt-1 text-3xl font-bold">{w.current?.wind_speed_kmh ?? 0} km/h</div>
                <div className="mt-1 text-xs text-slate-400">Humidity: {w.current?.humidity_pct ?? "—"}%</div>
              </Card>
              <Card>
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Disruption Risk</span>
                  <CloudRain className="h-4 w-4 text-amber-500" />
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <span className="text-2xl font-bold">{w.risk_score ?? 0}/100</span>
                  <Badge tone={statusTone(w.risk_level || "Low")}>{w.risk_level || "Low"}</Badge>
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  {(w.risk_reasons || []).join(", ") || "Nominal route conditions"}
                </div>
              </Card>
            </div>

            {/* 7-day Forecast Charts */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="7-Day Temperature Trend (°C)" subtitle="Daily high & low from Open-Meteo" />
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={w.daily_forecast}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Line type="monotone" dataKey="temp_max_c" name="Max °C" stroke="#6D5AE6" strokeWidth={2} />
                      <Line type="monotone" dataKey="temp_min_c" name="Min °C" stroke="#0EA5E9" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="7-Day Precipitation & Wind Forecast" subtitle="Rainfall (mm) & max wind (km/h)" />
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={w.daily_forecast}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="precipitation_mm" name="Rain (mm)" fill="#0EA5E9" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="wind_speed_max_kmh" name="Wind (km/h)" fill="#4F46E5" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>
          </>
        ) : null}

        {/* Warehouse Hub Weather Cards */}
        <Card>
          <CardHeader title="Global Warehouse Weather Watch" subtitle="Live Open-Meteo conditions at distribution hubs" />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {(warehousesQ.data || []).map((wh) => (
              <div key={wh.warehouse_id} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">{wh.warehouse_code} — {wh.warehouse_name}</span>
                  <Badge tone={statusTone(wh.risk_level || wh.status)}>{wh.risk_level || wh.status}</Badge>
                </div>
                {wh.current ? (
                  <div className="mt-2 text-slate-600">
                    {wh.current.temperature_c}°C · {wh.current.condition_label} · Rain {wh.current.precipitation_mm}mm · Wind {wh.current.wind_speed_kmh} km/h
                  </div>
                ) : (
                  <div className="mt-2 text-slate-400">Weather unavailable</div>
                )}
              </div>
            ))}
          </div>
        </Card>

        {/* Shipment Weather Risk Table */}
        <Card className="overflow-hidden p-0">
          <div className="p-5 pb-3">
            <CardHeader
              title="Active Shipment Weather Risk Analysis"
              subtitle={`${shipmentRiskQ.data?.high_risk_count || 0} high/critical risk shipments out of ${shipmentRiskQ.data?.evaluated_shipments || 0} evaluated`}
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Shipment</th>
                  <th className="px-4 py-3">Corridor</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Weather Risk</th>
                  <th className="px-4 py-3">Primary Weather Factors</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(shipmentRiskQ.data?.shipments || []).map((s) => (
                  <tr key={s.shipment_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <Link href={`/shipments/${s.shipment_id}`} className="font-semibold text-[#4F46E5] hover:underline">
                        {s.shipment_code}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">{s.origin} → {s.destination}</td>
                    <td className="px-4 py-3"><Badge tone={statusTone(s.status)}>{s.status}</Badge></td>
                    <td className="px-4 py-3">
                      <Badge tone={statusTone(s.weather_risk_level)}>
                        {s.weather_risk_level} {s.weather_risk_score !== null ? `(${s.weather_risk_score})` : ""}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{s.factors.join(" · ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
