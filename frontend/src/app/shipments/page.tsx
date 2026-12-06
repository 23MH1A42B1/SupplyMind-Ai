"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, Plus, Search, Sparkles } from "lucide-react";
import { z } from "zod";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorBanner,
  Input,
  LoadingState,
  Modal,
  Select,
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { shipmentSchema } from "@/lib/schemas";
import { formatDateTime } from "@/lib/utils";

type ShipmentForm = z.infer<typeof shipmentSchema>;

function ShipmentsPageContent() {
  const sp = useSearchParams();
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();

  const [search, setSearch] = useState(sp.get("search") || "");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [modalOpen, setModalOpen] = useState(false);
  const [formErr, setFormErr] = useState<string | null>(null);

  useEffect(() => {
    const q = sp.get("search");
    if (q) setSearch(q);
  }, [sp]);

  const listQ = useQuery({
    queryKey: ["shipments-list", search, statusFilter, page],
    queryFn: () => {
      const qs = new URLSearchParams({
        page: String(page),
        page_size: "15",
        ...(search ? { search } : {}),
        ...(statusFilter ? { status: statusFilter } : {}),
      }).toString();
      return apiRequest<{
        items: Array<{
          id: number;
          shipment_code: string;
          origin_city: string;
          origin_country: string;
          destination_city: string;
          destination_country: string;
          distance_km?: number;
          carrier: string;
          status: string;
          supplier_name?: string;
          expected_delivery: string;
          actual_delivery?: string;
          is_demo: boolean;
        }>;
        total: number;
      }>(`/shipments?${qs}`);
    },
  });

  const etaQ = useQuery({
    queryKey: ["eta-predictions"],
    queryFn: () =>
      apiRequest<{
        is_ml_trained: boolean;
        prediction_source: string;
        metrics?: { mae_hours?: number; rmse_hours?: number };
        predictions: Array<{
          shipment_id: number;
          shipment_code: string;
          original_expected_delivery: string;
          ml_predicted_delivery: string;
          expected_delay_hours: number;
          delay_probability: number;
          weather_risk: string;
          limitation_note: string;
        }>;
      }>("/eta/predictions"),
  });

  const trainEtaMut = useMutation({
    mutationFn: () => apiRequest("/eta/predict", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["eta-predictions"] }),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { isSubmitting },
  } = useForm<ShipmentForm>({
    resolver: zodResolver(shipmentSchema),
    defaultValues: {
      shipment_code: "",
      origin_city: "Munich",
      origin_country: "Germany",
      origin_lat: 48.1351,
      origin_lon: 11.582,
      destination_city: "Rotterdam",
      destination_country: "Netherlands",
      destination_lat: 51.9244,
      destination_lon: 4.4777,
      carrier: "DHL Global Forwarding",
      status: "In Transit",
      expected_delivery: new Date(Date.now() + 86400_000 * 3).toISOString().slice(0, 16),
      quantity: 50,
    },
  });

  const onSubmit = async (values: ShipmentForm) => {
    setFormErr(null);
    try {
      await apiRequest("/shipments", {
        method: "POST",
        body: JSON.stringify({
          ...values,
          expected_delivery: new Date(values.expected_delivery).toISOString(),
        }),
      });
      setModalOpen(false);
      reset();
      await queryClient.invalidateQueries({ queryKey: ["shipments-list"] });
      await queryClient.invalidateQueries({ queryKey: ["eta-predictions"] });
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : "Failed to create shipment");
    }
  };

  const etaMap = new Map(
    (etaQ.data?.predictions || []).map((e) => [e.shipment_id, e])
  );
  const totalPages = Math.max(1, Math.ceil((listQ.data?.total || 0) / 15));

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Shipments & ML ETA Prediction
            </h1>
            <p className="text-sm text-slate-500">
              Route tracking via stored coordinates, carrier milestones, and weather-aware XGBoost ETA forecasting
            </p>
          </div>
          <div className="flex gap-2">
            {canWrite && (
              <>
                <Button
                  variant="outline"
                  onClick={() => trainEtaMut.mutate()}
                  loading={trainEtaMut.isPending}
                >
                  <Sparkles className="h-4 w-4" /> Train ETA Model
                </Button>
                <Button onClick={() => setModalOpen(true)}>
                  <Plus className="h-4 w-4" /> Create Shipment
                </Button>
              </>
            )}
          </div>
        </div>

        {etaQ.data && (
          <Card className="border-indigo-100 bg-indigo-50/40">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <span className="font-semibold text-slate-900">ETA Engine: </span>
                <Badge tone={etaQ.data.is_ml_trained ? "success" : "warning"}>
                  {etaQ.data.prediction_source}
                </Badge>
                {etaQ.data.metrics && (
                  <span className="ml-3 text-slate-600">
                    MAE: {etaQ.data.metrics.mae_hours}h · RMSE: {etaQ.data.metrics.rmse_hours}h
                  </span>
                )}
              </div>
              <span className="text-slate-500">
                Note: Live road traffic telemetry is excluded when unavailable; ETA uses distance, dispatch & Open-Meteo weather.
              </span>
            </div>
          </Card>
        )}

        <Card>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search SHP code, city, carrier..."
                className="pl-9"
              />
            </div>
            <Select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Statuses</option>
              <option value="Pending">Pending</option>
              <option value="Processing">Processing</option>
              <option value="In Transit">In Transit</option>
              <option value="Delayed">Delayed</option>
              <option value="Delivered">Delivered</option>
              <option value="Cancelled">Cancelled</option>
            </Select>
          </div>
        </Card>

        {listQ.isError && <ErrorBanner message="Unable to load shipments." />}
        {listQ.isLoading ? (
          <LoadingState />
        ) : (
          <Card className="overflow-hidden p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Shipment</th>
                    <th className="px-4 py-3">Route</th>
                    <th className="px-4 py-3">Carrier</th>
                    <th className="px-4 py-3">Expected ETA</th>
                    <th className="px-4 py-3">ML Delay Est.</th>
                    <th className="px-4 py-3">Weather Risk</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">View</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(listQ.data?.items || []).map((s) => {
                    const eta = etaMap.get(s.id);
                    return (
                      <tr key={s.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <Link
                            href={`/shipments/${s.id}`}
                            className="font-semibold text-[#4F46E5] hover:underline"
                          >
                            {s.shipment_code}
                          </Link>
                          <div className="text-xs text-slate-400">
                            {s.distance_km ? `${s.distance_km} km` : "—"}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-700">
                          {s.origin_city} → {s.destination_city}
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-600">{s.carrier}</td>
                        <td className="px-4 py-3 text-xs text-slate-600">
                          {formatDateTime(s.expected_delivery)}
                        </td>
                        <td className="px-4 py-3 text-xs">
                          {eta ? (
                            <span className={eta.expected_delay_hours > 2 ? "font-semibold text-amber-700" : "text-slate-600"}>
                              {eta.expected_delay_hours >= 0 ? `+${eta.expected_delay_hours}h` : `${eta.expected_delay_hours}h`} ({Math.round(eta.delay_probability * 100)}%)
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {eta ? (
                            <Badge tone={statusTone(eta.weather_risk)}>{eta.weather_risk}</Badge>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={statusTone(s.status)}>{s.status}</Badge>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Link
                            href={`/shipments/${s.id}`}
                            className="inline-flex rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                          >
                            <Eye className="h-4 w-4" />
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
              <span>Page {page} of {totalPages} ({listQ.data?.total || 0} shipments)</span>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
                <Button size="sm" variant="outline" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          </Card>
        )}
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Shipment">
        {formErr && <div className="mb-3"><ErrorBanner message={formErr} /></div>}
        <form onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Shipment Code</label>
            <Input placeholder="SHP-2050" {...register("shipment_code")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Carrier</label>
            <Input {...register("carrier")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Origin City</label>
            <Input {...register("origin_city")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Origin Country</label>
            <Input {...register("origin_country")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Origin Lat / Lon</label>
            <div className="flex gap-2">
              <Input type="number" step="0.0001" {...register("origin_lat")} />
              <Input type="number" step="0.0001" {...register("origin_lon")} />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Destination City</label>
            <Input {...register("destination_city")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Destination Country</label>
            <Input {...register("destination_country")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Dest Lat / Lon</label>
            <div className="flex gap-2">
              <Input type="number" step="0.0001" {...register("destination_lat")} />
              <Input type="number" step="0.0001" {...register("destination_lon")} />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Expected Delivery</label>
            <Input type="datetime-local" {...register("expected_delivery")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Status</label>
            <Select {...register("status")}>
              <option value="Pending">Pending</option>
              <option value="Processing">Processing</option>
              <option value="In Transit">In Transit</option>
              <option value="Delayed">Delayed</option>
            </Select>
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" loading={isSubmitting}>Create Shipment</Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

export default function ShipmentsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading shipments..." />}>
      <ShipmentsPageContent />
    </Suspense>
  );
}
