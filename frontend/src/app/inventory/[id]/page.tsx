"use client";

import React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import {
  Area,
  AreaChart,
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
import { formatCurrency, formatDateTime, formatNumber } from "@/lib/utils";

export default function ProductDetailPage() {
  const { id } = useParams<{ id: string }>();

  const detailQ = useQuery({
    queryKey: ["product-detail", id],
    queryFn: () =>
      apiRequest<{
        id: number;
        sku: string;
        name: string;
        description?: string;
        category_name?: string;
        supplier_name?: string;
        warehouse_name?: string;
        unit_price: number;
        current_stock: number;
        minimum_stock: number;
        reorder_quantity: number;
        maximum_stock: number;
        inventory_value: number;
        stock_status: string;
        lead_time_days: number;
        movements: Array<{
          id: number;
          movement_type: string;
          quantity_delta: number;
          stock_after: number;
          reference_type?: string;
          notes?: string;
          created_at: string;
        }>;
        sales_history: Array<{ date: string; quantity: number; revenue: number }>;
      }>(`/inventory/${id}`),
  });

  const p = detailQ.data;

  return (
    <AppShell>
      <div className="space-y-6">
        <Link
          href="/inventory"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[#6D5AE6] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Inventory
        </Link>

        {detailQ.isError && <ErrorBanner message="Failed to load product details." />}
        {detailQ.isLoading || !p ? (
          <LoadingState />
        ) : (
          <>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h1 className="text-2xl font-bold text-slate-900">{p.name}</h1>
                  <Badge tone={statusTone(p.stock_status)}>{p.stock_status}</Badge>
                </div>
                <p className="mt-1 text-sm text-slate-500">
                  SKU: {p.sku} · Category: {p.category_name} · Warehouse: {p.warehouse_name}
                </p>
              </div>
              <Link
                href={`/demand?product_id=${p.id}`}
                className="rounded-lg bg-[#6D5AE6] px-4 py-2 text-sm font-medium text-white hover:bg-[#5B48D4]"
              >
                Forecast Demand for SKU
              </Link>
            </div>

            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Card>
                <div className="text-xs text-slate-500">Current Stock</div>
                <div className="mt-1 text-2xl font-bold">{formatNumber(p.current_stock)}</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Inventory Value</div>
                <div className="mt-1 text-2xl font-bold">{formatCurrency(p.inventory_value)}</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Min / Reorder Qty</div>
                <div className="mt-1 text-2xl font-bold">
                  {p.minimum_stock} / {p.reorder_quantity}
                </div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Lead Time</div>
                <div className="mt-1 text-2xl font-bold">{p.lead_time_days} days</div>
              </Card>
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Historical Demand Trend" subtitle="Daily units sold" />
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={p.sales_history}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Area type="monotone" dataKey="quantity" stroke="#6D5AE6" fill="#6D5AE6" fillOpacity={0.2} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="Stock Movement History" subtitle="Recent inbound & outbound ledger" />
                <div className="max-h-64 space-y-2 overflow-y-auto">
                  {p.movements.map((m) => (
                    <div
                      key={m.id}
                      className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-semibold capitalize text-slate-800">{m.movement_type}</span>
                        <span className="ml-2 text-slate-500">{m.notes || m.reference_type}</span>
                      </div>
                      <div className="text-right">
                        <span className={m.quantity_delta >= 0 ? "font-bold text-[#16A34A]" : "font-bold text-[#DC2626]"}>
                          {m.quantity_delta >= 0 ? `+${m.quantity_delta}` : m.quantity_delta}
                        </span>
                        <div className="text-[10px] text-slate-400">
                          After: {m.stock_after} · {formatDateTime(m.created_at)}
                        </div>
                      </div>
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
