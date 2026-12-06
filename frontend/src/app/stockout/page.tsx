"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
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

export default function StockoutPredictionPage() {
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();
  const [riskFilter, setRiskFilter] = useState("");

  const stockQ = useQuery({
    queryKey: ["stockout-predictions", riskFilter],
    queryFn: () =>
      apiRequest<{
        is_ml_trained: boolean;
        prediction_source: string;
        metrics?: { accuracy: number; f1_score: number; roc_auc: number };
        feature_importance: Record<string, number>;
        predictions: Array<{
          product_id: number;
          sku: string;
          product_name: string;
          current_stock: number;
          minimum_stock: number;
          avg_daily_sales: number;
          lead_time_days: number;
          pending_po_qty: number;
          stockout_probability: number;
          risk_level: string;
          estimated_days_until_stockout: number;
          suggested_reorder_quantity: number;
          suggested_reorder_date?: string | null;
        }>;
      }>(`/stockout/predictions${riskFilter ? `?risk_level=${riskFilter}` : ""}`),
  });

  const trainMut = useMutation({
    mutationFn: () => apiRequest("/stockout/predict", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["stockout-predictions"] }),
  });

  const data = stockQ.data;
  const importanceData = data
    ? Object.entries(data.feature_importance).map(([feature, weight]) => ({
        feature,
        importance: Number((weight * 100).toFixed(1)),
      }))
    : [];

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">ML Stockout Risk Prediction</h1>
            <p className="text-sm text-slate-500">
              XGBoost Classifier estimating stockout probability, days of cover, and reorder quantities
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Select value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)} className="w-40">
              <option value="">All Risk Levels</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </Select>
            {canWrite && (
              <Button onClick={() => trainMut.mutate()} loading={trainMut.isPending}>
                <Sparkles className="h-4 w-4" /> Train XGBoost Classifier
              </Button>
            )}
          </div>
        </div>

        {stockQ.isError && <ErrorBanner message="Unable to load stockout predictions." />}
        {stockQ.isLoading || !data ? (
          <LoadingState />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <Card>
                <div className="text-xs text-slate-500">Model Status</div>
                <div className="mt-2">
                  <Badge tone={data.is_ml_trained ? "success" : "warning"}>
                    {data.prediction_source}
                  </Badge>
                </div>
                {data.metrics && (
                  <p className="mt-2 text-xs text-slate-600">
                    Accuracy: {(data.metrics.accuracy * 100).toFixed(1)}% · F1: {data.metrics.f1_score} · ROC-AUC: {data.metrics.roc_auc}
                  </p>
                )}
              </Card>

              <Card className="lg:col-span-2">
                <CardHeader title="Explainability — Feature Importance (%)" subtitle="Top signals driving XGBoost stockout risk" />
                <div className="h-44">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={importanceData} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis dataKey="feature" type="category" width={140} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="importance" fill="#6D5AE6" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>

            <Card className="overflow-hidden p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">SKU / Product</th>
                      <th className="px-4 py-3 text-right">Stock / Min</th>
                      <th className="px-4 py-3 text-right">Avg Daily Sales</th>
                      <th className="px-4 py-3 text-right">Est. Days Cover</th>
                      <th className="px-4 py-3 text-right">Probability</th>
                      <th className="px-4 py-3">Risk Level</th>
                      <th className="px-4 py-3 text-right">Suggested Reorder</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.predictions.slice(0, 40).map((p) => (
                      <tr key={p.product_id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <Link href={`/inventory/${p.product_id}`} className="font-semibold text-[#4F46E5] hover:underline">
                            {p.product_name}
                          </Link>
                          <div className="text-xs text-slate-400">{p.sku}</div>
                        </td>
                        <td className="px-4 py-3 text-right">{p.current_stock} / {p.minimum_stock}</td>
                        <td className="px-4 py-3 text-right">{p.avg_daily_sales}/d</td>
                        <td className="px-4 py-3 text-right font-medium">{p.estimated_days_until_stockout}d</td>
                        <td className="px-4 py-3 text-right font-semibold">{Math.round(p.stockout_probability * 100)}%</td>
                        <td className="px-4 py-3"><Badge tone={statusTone(p.risk_level)}>{p.risk_level}</Badge></td>
                        <td className="px-4 py-3 text-right text-xs">
                          {p.suggested_reorder_quantity > 0 ? (
                            <span className="font-semibold text-[#6D5AE6]">
                              +{p.suggested_reorder_quantity} units ({p.suggested_reorder_date || "Immediate"})
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}
