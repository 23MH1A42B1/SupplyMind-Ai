"use client";

import React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Card,
  CardHeader,
  ErrorBanner,
  LoadingState,
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";

export default function SupplierDetailPage() {
  const { id } = useParams<{ id: string }>();

  const detailQ = useQuery({
    queryKey: ["supplier-detail", id],
    queryFn: () =>
      apiRequest<{
        id: number;
        supplier_code: string;
        name: string;
        contact_person?: string;
        email?: string;
        phone?: string;
        address?: string;
        city?: string;
        country?: string;
        product_categories: string[];
        avg_delivery_time_days: number;
        on_time_delivery_rate: number;
        order_fulfillment_rate: number;
        historical_delays: number;
        quality_score: number;
        predicted_risk?: {
          risk_score: number;
          risk_category: string;
          explanation: string;
          contributing_factors: string[];
        };
        products: Array<{ id: number; sku: string; name: string; unit_price: number }>;
        purchase_orders: Array<{ id: number; po_number: string; status: string; order_date: string; total_amount: number }>;
        shipments: Array<{ id: number; shipment_code: string; status: string; destination: string }>;
      }>(`/suppliers/${id}`),
  });

  const s = detailQ.data;
  const chartData = s
    ? [
        { metric: "On-Time %", score: s.on_time_delivery_rate },
        { metric: "Fulfillment %", score: s.order_fulfillment_rate },
        { metric: "Quality", score: s.quality_score },
      ]
    : [];

  return (
    <AppShell>
      <div className="space-y-6">
        <Link href="/suppliers" className="inline-flex items-center gap-1.5 text-sm font-medium text-[#6D5AE6] hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Suppliers
        </Link>

        {detailQ.isError && <ErrorBanner message="Failed to load supplier profile." />}
        {detailQ.isLoading || !s ? (
          <LoadingState />
        ) : (
          <>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h1 className="text-2xl font-bold text-slate-900">{s.name}</h1>
                  {s.predicted_risk && (
                    <Badge tone={statusTone(s.predicted_risk.risk_category)}>
                      ML Risk: {s.predicted_risk.risk_category} ({s.predicted_risk.risk_score}/100)
                    </Badge>
                  )}
                </div>
                <p className="mt-1 text-sm text-slate-500">
                  {s.supplier_code} · {s.city}, {s.country} · Contact: {s.contact_person || "—"} ({s.email || "—"})
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Card>
                <div className="text-xs text-slate-500">On-Time Delivery</div>
                <div className="mt-1 text-2xl font-bold">{s.on_time_delivery_rate}%</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Order Fulfillment</div>
                <div className="mt-1 text-2xl font-bold">{s.order_fulfillment_rate}%</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Quality Score</div>
                <div className="mt-1 text-2xl font-bold">{s.quality_score}/100</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Avg Lead Time / Delays</div>
                <div className="mt-1 text-2xl font-bold">
                  {s.avg_delivery_time_days}d · {s.historical_delays}
                </div>
              </Card>
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Historical SLA Scorecard" subtitle="Observed supplier KPIs" />
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="metric" tick={{ fontSize: 12 }} />
                      <YAxis domain={[0, 100]} />
                      <Tooltip />
                      <Bar dataKey="score" fill="#6D5AE6" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="Predicted Risk Assessment" subtitle="Random Forest classification vs historical SLA" />
                {s.predicted_risk ? (
                  <div className="space-y-3 text-sm">
                    <p className="text-slate-700">{s.predicted_risk.explanation}</p>
                    <div className="space-y-1.5">
                      <div className="text-xs font-semibold uppercase text-slate-400">Contributing Factors</div>
                      {s.predicted_risk.contributing_factors.map((f, idx) => (
                        <div key={idx} className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">
                          • {f}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">Risk assessment unavailable.</p>
                )}
              </Card>
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Supplied Products" subtitle={`${s.products.length} catalog SKUs`} />
                <div className="max-h-60 space-y-2 overflow-y-auto">
                  {s.products.map((p) => (
                    <Link
                      key={p.id}
                      href={`/inventory/${p.id}`}
                      className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs hover:bg-slate-100"
                    >
                      <span className="font-medium text-slate-800">{p.name} ({p.sku})</span>
                      <span className="font-semibold text-slate-700">{formatCurrency(p.unit_price)}</span>
                    </Link>
                  ))}
                </div>
              </Card>

              <Card>
                <CardHeader title="Recent Purchase Orders & Shipments" />
                <div className="max-h-60 space-y-2 overflow-y-auto text-xs">
                  {s.purchase_orders.map((po) => (
                    <div key={po.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                      <span><strong>{po.po_number}</strong> · {po.order_date}</span>
                      <div className="flex items-center gap-2">
                        <span>{formatCurrency(po.total_amount)}</span>
                        <Badge tone={statusTone(po.status)}>{po.status}</Badge>
                      </div>
                    </div>
                  ))}
                  {s.shipments.map((sh) => (
                    <Link
                      key={sh.id}
                      href={`/shipments/${sh.id}`}
                      className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 hover:bg-slate-50"
                    >
                      <span><strong>{sh.shipment_code}</strong> → {sh.destination}</span>
                      <Badge tone={statusTone(sh.status)}>{sh.status}</Badge>
                    </Link>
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
