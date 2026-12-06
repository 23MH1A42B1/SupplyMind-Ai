"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { ShipmentRouteMap } from "@/components/maps/ShipmentRouteMap";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorBanner,
  LoadingState,
  Select,
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatDateTime } from "@/lib/utils";

export default function ShipmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();
  const [nextStatus, setNextStatus] = useState("");

  const detailQ = useQuery({
    queryKey: ["shipment-detail", id],
    queryFn: () =>
      apiRequest<{
        id: number;
        shipment_code: string;
        supplier_name?: string;
        warehouse_name?: string;
        origin_city: string;
        origin_country: string;
        origin_lat: number;
        origin_lon: number;
        destination_city: string;
        destination_country: string;
        destination_lat: number;
        destination_lon: number;
        route_waypoints: Array<{ lat: number; lon: number; label?: string }>;
        distance_km?: number;
        carrier: string;
        status: string;
        dispatch_date?: string;
        expected_delivery: string;
        actual_delivery?: string;
        tracking_disclaimer: string;
        items: Array<{ product_id: number; sku?: string; product_name?: string; quantity: number }>;
        events: Array<{ id: number; event_time: string; location: string; status: string; description: string }>;
      }>(`/shipments/${id}`),
  });

  const updateMut = useMutation({
    mutationFn: (status: string) =>
      apiRequest(`/shipments/${id}`, {
        method: "PUT",
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["shipment-detail", id] });
      queryClient.invalidateQueries({ queryKey: ["shipments-list"] });
    },
  });

  const s = detailQ.data;

  return (
    <AppShell>
      <div className="space-y-6">
        <Link href="/shipments" className="inline-flex items-center gap-1.5 text-sm font-medium text-[#6D5AE6] hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Shipments
        </Link>

        {detailQ.isError && <ErrorBanner message="Failed to load shipment details." />}
        {detailQ.isLoading || !s ? (
          <LoadingState />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h1 className="text-2xl font-bold text-slate-900">{s.shipment_code}</h1>
                  <Badge tone={statusTone(s.status)}>{s.status}</Badge>
                </div>
                <p className="mt-1 text-sm text-slate-500">
                  {s.origin_city}, {s.origin_country} → {s.destination_city}, {s.destination_country} · Carrier: {s.carrier} · {s.distance_km} km
                </p>
              </div>
              {canWrite && (
                <div className="flex items-center gap-2">
                  <Select
                    value={nextStatus || s.status}
                    onChange={(e) => setNextStatus(e.target.value)}
                    className="w-40"
                  >
                    <option value="Pending">Pending</option>
                    <option value="Processing">Processing</option>
                    <option value="In Transit">In Transit</option>
                    <option value="Delayed">Delayed</option>
                    <option value="Delivered">Delivered</option>
                    <option value="Cancelled">Cancelled</option>
                  </Select>
                  <Button
                    onClick={() => updateMut.mutate(nextStatus || s.status)}
                    loading={updateMut.isPending}
                  >
                    Update Status
                  </Button>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <Card>
                <div className="text-xs text-slate-500">Dispatch Date</div>
                <div className="mt-1 text-sm font-semibold">{formatDateTime(s.dispatch_date)}</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Expected Delivery</div>
                <div className="mt-1 text-sm font-semibold">{formatDateTime(s.expected_delivery)}</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Actual Delivery</div>
                <div className="mt-1 text-sm font-semibold">{formatDateTime(s.actual_delivery)}</div>
              </Card>
            </div>

            <Card>
              <CardHeader
                title="Stored Route Corridor Map"
                subtitle={s.tracking_disclaimer}
              />
              <ShipmentRouteMap
                originLat={s.origin_lat}
                originLon={s.origin_lon}
                originLabel={`${s.origin_city}, ${s.origin_country}`}
                destLat={s.destination_lat}
                destLon={s.destination_lon}
                destLabel={`${s.destination_city}, ${s.destination_country}`}
                waypoints={s.route_waypoints}
              />
            </Card>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Cargo Manifest" />
                <div className="space-y-2 text-xs">
                  {s.items.map((it, idx) => (
                    <div key={idx} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                      <span className="font-medium text-slate-800">{it.product_name} ({it.sku})</span>
                      <span className="font-semibold">{it.quantity} units</span>
                    </div>
                  ))}
                </div>
              </Card>

              <Card>
                <CardHeader title="Shipment Event Timeline" />
                <div className="space-y-2.5">
                  {s.events.map((ev) => (
                    <div key={ev.id} className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-900">{ev.status} · {ev.location}</span>
                        <span className="text-slate-400">{formatDateTime(ev.event_time)}</span>
                      </div>
                      <p className="mt-1 text-slate-600">{ev.description}</p>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
