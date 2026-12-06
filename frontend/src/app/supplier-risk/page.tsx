"use client";

import React from "react";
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
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

export default function SupplierRiskPage() {
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();

  const riskQ = useQuery({
    queryKey: ["supplier-risks"],
    queryFn: () =>
      apiRequest<{
        is_ml_trained: boolean;
        prediction_source: string;
        metrics?: { accuracy: number; f1_score: number };
        predictions: Array<{
          supplier_id: number;
          supplier_code: string;
          supplier_name: string;
          country?: string;
          risk_score: number;
          risk_category: string;
          historical_on_time_rate: number;
          historical_quality_score: number;
          historical_delays: number;
          avg_delivery_time_days: number;
          contributing_factors: string[];
        }>;
      }>("/supplier-risk/predictions"),
  });

  const trainMut = useMutation({
    mutationFn: () => apiRequest("/supplier-risk/predict", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["supplier-risks"] }),
  });

  const data = riskQ.data;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Supplier Risk Intelligence</h1>
            <p className="text-sm text-slate-500">
              Random Forest risk classification compared against historical SLA metrics
            </p>
          </div>
          {canWrite && (
            <Button onClick={() => trainMut.mutate()} loading={trainMut.isPending}>
              <Sparkles className="h-4 w-4" /> Train Random Forest Model
            </Button>
          )}
        </div>

        {riskQ.isError && <ErrorBanner message="Failed to load supplier risk predictions." />}
        {riskQ.isLoading || !data ? (
          <LoadingState />
        ) : (
          <>
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-slate-800">Model:</span>
                  <Badge tone={data.is_ml_trained ? "success" : "warning"}>{data.prediction_source}</Badge>
                </div>
                {data.metrics && (
                  <span className="text-slate-600">
                    Validation Accuracy: {(data.metrics.accuracy * 100).toFixed(1)}% · F1 Score: {data.metrics.f1_score}
                  </span>
                )}
              </div>
            </Card>

            <Card>
              <CardHeader title="Supplier Risk Comparison" subtitle="Predicted Risk Score (0-100) vs Historical On-Time Rate (%)" />
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.predictions.slice(0, 12)}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="supplier_code" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Bar dataKey="risk_score" name="Predicted Risk Score" fill="#DC2626" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="historical_on_time_rate" name="Historical On-Time %" fill="#16A34A" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="overflow-hidden p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Supplier</th>
                      <th className="px-4 py-3">Predicted Risk</th>
                      <th className="px-4 py-3 text-right">Risk Score</th>
                      <th className="px-4 py-3 text-right">Hist. On-Time</th>
                      <th className="px-4 py-3 text-right">Hist. Delays</th>
                      <th className="px-4 py-3">Key Risk Drivers</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.predictions.map((s) => (
                      <tr key={s.supplier_id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <Link href={`/suppliers/${s.supplier_id}`} className="font-semibold text-[#4F46E5] hover:underline">
                            {s.supplier_name}
                          </Link>
                          <div className="text-xs text-slate-400">{s.supplier_code} · {s.country}</div>
                        </td>
                        <td className="px-4 py-3"><Badge tone={statusTone(s.risk_category)}>{s.risk_category}</Badge></td>
                        <td className="px-4 py-3 text-right font-bold">{s.risk_score}</td>
                        <td className="px-4 py-3 text-right">{s.historical_on_time_rate}%</td>
                        <td className="px-4 py-3 text-right">{s.historical_delays}</td>
                        <td className="px-4 py-3 text-xs text-slate-600">{s.contributing_factors.join(" · ")}</td>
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
