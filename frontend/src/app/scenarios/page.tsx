"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FlaskConical, Play } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  Input,
  Select,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";

interface SimulationResult {
  scenario_type: string;
  is_estimate: boolean;
  disclaimer: string;
  baseline: {
    total_inventory_units: number;
    high_risk_products: number;
    avg_days_of_cover: number;
    delayed_shipments: number;
  };
  simulated: {
    total_inventory_units: number;
    high_risk_products: number;
    avg_days_of_cover: number;
    potentially_delayed_shipments: number;
    estimated_delay_hours_added: number;
  };
  impact_summary: {
    additional_skus_at_risk: number;
    cover_change_days: number;
    recommended_extra_units: number;
  };
  newly_exposed_products: Array<{
    product_id: number;
    sku: string;
    product_name: string;
    baseline_risk: string;
    simulated_days_cover: number;
    suggested_buffer_units: number;
  }>;
  suggested_actions: string[];
}

export default function ScenariosPage() {
  const [scenarioType, setScenarioType] = useState("demand_surge_20");
  const [demandPct, setDemandPct] = useState(20);
  const [delayDays, setDelayDays] = useState(0);
  const [weatherSev, setWeatherSev] = useState("none");
  const [invPct, setInvPct] = useState(0);

  const presetsQ = useQuery({
    queryKey: ["scenario-presets"],
    queryFn: () =>
      apiRequest<{
        presets: Array<{
          scenario_type: string;
          title: string;
          description: string;
          defaults: Record<string, unknown>;
        }>;
      }>("/scenarios"),
  });

  const simMut = useMutation({
    mutationFn: () =>
      apiRequest<SimulationResult>("/scenarios/simulate", {
        method: "POST",
        body: JSON.stringify({
          scenario_type: scenarioType,
          demand_change_pct: demandPct,
          supplier_delay_days: delayDays,
          weather_severity: weatherSev,
          inventory_change_pct: invPct,
        }),
      }),
  });

  const selectPreset = (p: { scenario_type: string; defaults: Record<string, unknown> }) => {
    setScenarioType(p.scenario_type);
    setDemandPct(Number(p.defaults.demand_change_pct ?? 0));
    setDelayDays(Number(p.defaults.supplier_delay_days ?? 0));
    setWeatherSev(String(p.defaults.weather_severity ?? "none"));
    setInvPct(Number(p.defaults.inventory_change_pct ?? 0));
  };

  const res = simMut.data;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">What-If Scenario Simulator</h1>
            <p className="text-sm text-slate-500">
              Stress-test inventory buffers, supplier lead times, and weather disruptions
            </p>
          </div>
          <Button onClick={() => simMut.mutate()} loading={simMut.isPending}>
            <Play className="h-4 w-4" /> Run Simulation
          </Button>
        </div>

        {/* Presets */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {(presetsQ.data?.presets || []).map((p) => (
            <button
              key={p.scenario_type}
              onClick={() => selectPreset(p)}
              className={`rounded-xl border p-3.5 text-left transition-all ${
                scenarioType === p.scenario_type
                  ? "border-[#6D5AE6] bg-violet-50/70"
                  : "border-slate-200 bg-white hover:border-slate-300"
              }`}
            >
              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                <FlaskConical className="h-3.5 w-3.5 text-[#6D5AE6]" />
                {p.title}
              </div>
              <p className="mt-1 text-[11px] text-slate-500">{p.description}</p>
            </button>
          ))}
        </div>

        {/* Custom Parameters */}
        <Card>
          <CardHeader title="Scenario Parameters" subtitle="Adjust perturbation assumptions" />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Demand Change (%)</label>
              <Input type="number" value={demandPct} onChange={(e) => setDemandPct(Number(e.target.value))} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Supplier Delay (Days)</label>
              <Input type="number" value={delayDays} onChange={(e) => setDelayDays(Number(e.target.value))} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Weather Severity</label>
              <Select value={weatherSev} onChange={(e) => setWeatherSev(e.target.value)}>
                <option value="none">None</option>
                <option value="moderate_rain">Moderate Rain (+8h)</option>
                <option value="heavy_rain">Heavy Rainfall (+22h)</option>
                <option value="storm">Severe Storm (+38h)</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Inventory Change (%)</label>
              <Input type="number" value={invPct} onChange={(e) => setInvPct(Number(e.target.value))} />
            </div>
          </div>
        </Card>

        {res && (
          <>
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
              <strong>Analytical Estimate:</strong> {res.disclaimer}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <div className="text-xs text-slate-500">High-Risk SKUs</div>
                <div className="mt-1 text-2xl font-bold">
                  {res.baseline.high_risk_products} →{" "}
                  <span className="text-[#DC2626]">{res.simulated.high_risk_products}</span>
                </div>
                <div className="text-xs text-slate-500">
                  +{res.impact_summary.additional_skus_at_risk} newly exposed
                </div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Avg Days of Cover</div>
                <div className="mt-1 text-2xl font-bold">
                  {res.baseline.avg_days_of_cover}d → {res.simulated.avg_days_of_cover}d
                </div>
                <div className="text-xs text-slate-500">
                  Delta: {res.impact_summary.cover_change_days} days
                </div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Shipments at Delay Risk</div>
                <div className="mt-1 text-2xl font-bold">
                  {res.baseline.delayed_shipments} → {res.simulated.potentially_delayed_shipments}
                </div>
                <div className="text-xs text-slate-500">
                  +{res.simulated.estimated_delay_hours_added}h added transit impact
                </div>
              </Card>
              <Card>
                <div className="text-xs text-slate-500">Recommended Buffer Stock</div>
                <div className="mt-1 text-2xl font-bold text-[#6D5AE6]">
                  +{res.impact_summary.recommended_extra_units} units
                </div>
              </Card>
            </div>

            <Card>
              <CardHeader title="Suggested Mitigation Actions" />
              <div className="space-y-2">
                {res.suggested_actions.map((act, i) => (
                  <div key={i} className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700">
                    • {act}
                  </div>
                ))}
              </div>
            </Card>

            {res.newly_exposed_products.length > 0 && (
              <Card className="overflow-hidden p-0">
                <div className="p-5 pb-2">
                  <CardHeader title="Newly Exposed Products Under Scenario" />
                </div>
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">SKU</th>
                      <th className="px-4 py-3">Product</th>
                      <th className="px-4 py-3">Baseline Risk</th>
                      <th className="px-4 py-3 text-right">Simulated Cover</th>
                      <th className="px-4 py-3 text-right">Suggested Buffer</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {res.newly_exposed_products.map((p) => (
                      <tr key={p.product_id}>
                        <td className="px-4 py-2.5 text-xs font-medium">{p.sku}</td>
                        <td className="px-4 py-2.5 text-xs">{p.product_name}</td>
                        <td className="px-4 py-2.5"><Badge tone="neutral">{p.baseline_risk}</Badge></td>
                        <td className="px-4 py-2.5 text-right text-xs font-semibold text-[#DC2626]">{p.simulated_days_cover}d</td>
                        <td className="px-4 py-2.5 text-right text-xs font-semibold text-[#6D5AE6]">+{p.suggested_buffer_units}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
