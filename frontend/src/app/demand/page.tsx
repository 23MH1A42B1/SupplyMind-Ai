"use client";

import React, { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Sparkles } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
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
} from "@/components/ui/primitives";
import { apiRequest, downloadFileFromApi } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

function DemandForecastPageContent() {
  const sp = useSearchParams();
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();

  const [productId, setProductId] = useState(sp.get("product_id") || "");
  const [horizonDays, setHorizonDays] = useState("30");
  const [granularity, setGranularity] = useState("daily");

  const productsQ = useQuery({
    queryKey: ["demand-product-options"],
    queryFn: () =>
      apiRequest<{ items: Array<{ id: number; sku: string; name: string }> }>(
        "/inventory?page=1&page_size=100"
      ),
  });

  const effectivePid = productId || String(productsQ.data?.items[0]?.id || "");

  const forecastQ = useQuery({
    queryKey: ["demand-forecast", effectivePid, horizonDays, granularity],
    queryFn: () =>
      apiRequest<{
        product_id: number;
        sku: string;
        product_name: string;
        is_ml_trained: boolean;
        prediction_source: string;
        total_predicted_demand: number;
        avg_daily_predicted: number;
        xgboost_metrics?: { mae: number; rmse: number; mape: number | null };
        sarima_metrics?: { mae: number | null; rmse: number | null; mape: number | null };
        historical: Array<{ date: string; actual: number }>;
        forecast: Array<{
          date: string;
          xgboost_predicted: number;
          lower_bound: number;
          upper_bound: number;
          sarima_predicted?: number | null;
        }>;
      }>(
        `/demand/forecast?product_id=${effectivePid}&horizon_days=${horizonDays}&granularity=${granularity}`
      ),
    enabled: Boolean(effectivePid),
  });

  const trainMut = useMutation({
    mutationFn: () => apiRequest("/demand/train", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["demand-forecast"] }),
  });

  const f = forecastQ.data;
  const chartData = [
    ...(f?.historical || []).map((h) => ({ date: h.date, actual: h.actual })),
    ...(f?.forecast || []).map((p) => ({
      date: p.date,
      xgboost_predicted: p.xgboost_predicted,
      sarima_predicted: p.sarima_predicted,
      lower_bound: p.lower_bound,
      upper_bound: p.upper_bound,
    })),
  ];

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">ML Demand Forecasting</h1>
            <p className="text-sm text-slate-500">
              Chronologically validated XGBoost Regression & SARIMA time-series forecasting
            </p>
          </div>
          <div className="flex gap-2">
            {effectivePid && (
              <Button
                variant="outline"
                onClick={() =>
                  downloadFileFromApi(
                    `/demand/forecast?product_id=${effectivePid}&horizon_days=${horizonDays}&granularity=${granularity}&export=csv`,
                    `demand_forecast_${f?.sku || effectivePid}.csv`
                  )
                }
              >
                <Download className="h-4 w-4" /> Export CSV
              </Button>
            )}
            {canWrite && (
              <Button onClick={() => trainMut.mutate()} loading={trainMut.isPending}>
                <Sparkles className="h-4 w-4" /> Train XGBoost + SARIMA
              </Button>
            )}
          </div>
        </div>

        <Card>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Select Product</label>
              <Select value={effectivePid} onChange={(e) => setProductId(e.target.value)}>
                {(productsQ.data?.items || []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.sku} — {p.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Forecast Horizon</label>
              <Select value={horizonDays} onChange={(e) => setHorizonDays(e.target.value)}>
                <option value="7">7 Days</option>
                <option value="14">14 Days</option>
                <option value="30">30 Days</option>
                <option value="60">60 Days</option>
                <option value="90">90 Days</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Granularity</label>
              <Select value={granularity} onChange={(e) => setGranularity(e.target.value)}>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </Select>
            </div>
          </div>
        </Card>

        {forecastQ.isError && <ErrorBanner message="Unable to generate demand forecast." />}
        {forecastQ.isLoading || !f ? (
          <LoadingState label="Running demand forecast pipeline..." />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <div className="text-xs text-slate-500">Prediction Source</div>
                <div className="mt-2">
                  <Badge tone={f.is_ml_trained ? "success" : "warning"}>
                    {f.prediction_source}
                  </Badge>
                </div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Total Predicted Demand</div>
                <div className="mt-1 text-2xl font-bold">{f.total_predicted_demand} units</div>
                <div className="text-xs text-slate-400">Avg {f.avg_daily_predicted}/day</div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">XGBoost Evaluation</div>
                <div className="mt-1 text-sm font-semibold">
                  {f.xgboost_metrics
                    ? `MAE ${f.xgboost_metrics.mae} · RMSE ${f.xgboost_metrics.rmse} · MAPE ${f.xgboost_metrics.mape ?? "—"}%`
                    : "Not yet trained"}
                </div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">SARIMA Evaluation</div>
                <div className="mt-1 text-sm font-semibold">
                  {f.sarima_metrics
                    ? `MAE ${f.sarima_metrics.mae ?? "—"} · RMSE ${f.sarima_metrics.rmse ?? "—"}`
                    : "Not yet trained"}
                </div>
              </Card>
            </div>

            <Card>
              <CardHeader
                title={`Historical vs Predicted Demand — ${f.product_name} (${f.sku})`}
                subtitle="Includes XGBoost forecast, 90% confidence interval band, and SARIMA comparison"
              />
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Area type="monotone" dataKey="upper_bound" name="Upper 90% CI" stroke="none" fill="#6D5AE6" fillOpacity={0.12} />
                    <Line type="monotone" dataKey="actual" name="Historical Actual" stroke="#111827" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="xgboost_predicted" name="XGBoost Forecast" stroke="#6D5AE6" strokeWidth={2.5} />
                    <Line type="monotone" dataKey="sarima_predicted" name="SARIMA Forecast" stroke="#0EA5E9" strokeWidth={2} strokeDasharray="4 4" />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}

export default function DemandForecastPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading demand forecasting..." />}>
      <DemandForecastPageContent />
    </Suspense>
  );
}
