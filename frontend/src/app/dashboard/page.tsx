"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Boxes,
  Check,
  CloudLightning,
  Clock,
  DollarSign,
  PackageCheck,
  ShieldAlert,
  Sparkles,
  Truck,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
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
  Select,
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatCurrency, formatDateTime, formatNumber } from "@/lib/utils";

const PIE_COLORS = ["#6D5AE6", "#0EA5E9", "#16A34A", "#F59E0B", "#DC2626", "#64748B"];

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const queryClient = useQueryClient();
  const [rangeKey, setRangeKey] = useState("30d");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  const queryParams =
    rangeKey === "custom" && customStart && customEnd
      ? `?range_key=custom&start_date=${customStart}&end_date=${customEnd}`
      : `?range_key=${rangeKey}`;

  const overviewQ = useQuery({
    queryKey: ["dashboard-overview", rangeKey, customStart, customEnd],
    queryFn: () =>
      apiRequest<{
        contains_demo_data: boolean;
        demo_notice?: string;
        kpis: {
          total_products: number;
          total_inventory_value: number;
          active_shipments: number;
          pending_orders: number;
          low_stock_products: number;
          high_risk_suppliers: number;
          predicted_shipment_delays: number;
          weather_risk_alerts: number;
        };
      }>(`/dashboard/overview${queryParams}`),
  });

  const analyticsQ = useQuery({
    queryKey: ["dashboard-analytics", rangeKey, customStart, customEnd],
    queryFn: () =>
      apiRequest<{
        demand_trends: Array<{ date: string; units: number; revenue: number }>;
        inventory_distribution: Array<{ category: string; units: number; value: number }>;
        shipment_status_distribution: Array<{ status: string; count: number }>;
        monthly_purchase_orders: Array<{ month: string; orders: number; total_amount: number }>;
        supplier_performance: Array<{ id: number; name: string; on_time_rate: number; quality_score: number }>;
        stockout_risk_distribution: Array<{ risk_level: string; count: number }>;
        shipment_delay_trends: Array<{ shipment: string; expected_delay_hours: number; delay_probability: number }>;
        weather_overview: Array<{ location: string; temperature_c: number; precipitation_mm: number; wind_speed_kmh: number; condition: string }>;
        top_suppliers: Array<{ id: number; name: string; on_time_rate: number; quality_score: number }>;
        low_stock_products: Array<{ product_id: number; sku: string; name: string; current_stock: number; minimum_stock: number; risk_level: string }>;
        shipments_requiring_attention: Array<{ shipment_id: number; shipment_code: string; origin: string; destination: string; status: string; expected_delay_hours: number }>;
        recent_activities: Array<{ id: number; action: string; entity_type: string; entity_id?: string; timestamp: string }>;
      }>(`/dashboard/analytics${queryParams}`),
  });

  const alertsQ = useQuery({
    queryKey: ["dashboard-alerts"],
    queryFn: () =>
      apiRequest<
        Array<{
          id: number;
          alert_type: string;
          severity: string;
          title: string;
          message: string;
          recommended_action?: string;
          status: string;
          requires_approval: boolean;
        }>
      >("/dashboard/alerts?status=active"),
  });

  const decisionMutation = useMutation({
    mutationFn: () => apiRequest("/dashboard/evaluate-decisions", { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dashboard-alerts"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
      queryClient.invalidateQueries({ queryKey: ["topbar-alerts"] });
    },
  });

  const resolveAlertMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) =>
      apiRequest(`/dashboard/alerts/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dashboard-alerts"] });
      queryClient.invalidateQueries({ queryKey: ["topbar-alerts"] });
    },
  });

  const kpis = overviewQ.data?.kpis;
  const analytics = analyticsQ.data;

  const kpiCards = kpis
    ? [
        { label: "Total Products", value: formatNumber(kpis.total_products), icon: Boxes, color: "text-[#6D5AE6] bg-violet-50", href: "/inventory" },
        { label: "Inventory Value", value: formatCurrency(kpis.total_inventory_value), icon: DollarSign, color: "text-[#4F46E5] bg-indigo-50", href: "/inventory" },
        { label: "Active Shipments", value: formatNumber(kpis.active_shipments), icon: Truck, color: "text-[#0EA5E9] bg-sky-50", href: "/shipments" },
        { label: "Pending Orders", value: formatNumber(kpis.pending_orders), icon: PackageCheck, color: "text-emerald-600 bg-emerald-50", href: "/inventory" },
        { label: "Low Stock SKUs", value: formatNumber(kpis.low_stock_products), icon: AlertTriangle, color: "text-amber-600 bg-amber-50", href: "/stockout" },
        { label: "High-Risk Suppliers", value: formatNumber(kpis.high_risk_suppliers), icon: ShieldAlert, color: "text-[#DC2626] bg-red-50", href: "/supplier-risk" },
        { label: "Predicted Delays", value: formatNumber(kpis.predicted_shipment_delays), icon: Clock, color: "text-amber-600 bg-amber-50", href: "/shipments" },
        { label: "Weather Risk Alerts", value: formatNumber(kpis.weather_risk_alerts), icon: CloudLightning, color: "text-[#0EA5E9] bg-sky-50", href: "/weather" },
      ]
    : [];

  return (
    <AppShell>
      <div className="space-y-6">
        {/* Header + Filters */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              Executive Intelligence Overview
            </h1>
            <p className="mt-0.5 text-sm text-slate-500">
              Real-time inventory, ML predictions, supplier SLAs, and Open-Meteo weather risk
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Select
              value={rangeKey}
              onChange={(e) => setRangeKey(e.target.value)}
              className="w-40"
              aria-label="Date range filter"
            >
              <option value="today">Today</option>
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
              <option value="90d">Last 90 days</option>
              <option value="custom">Custom range</option>
            </Select>
            {rangeKey === "custom" && (
              <>
                <Input
                  type="date"
                  value={customStart}
                  onChange={(e) => setCustomStart(e.target.value)}
                  className="w-36"
                />
                <Input
                  type="date"
                  value={customEnd}
                  onChange={(e) => setCustomEnd(e.target.value)}
                  className="w-36"
                />
              </>
            )}
            {user?.permissions?.can_write && (
              <Button
                onClick={() => decisionMutation.mutate()}
                loading={decisionMutation.isPending}
              >
                <Sparkles className="h-4 w-4" />
                Run Decision Engine
              </Button>
            )}
          </div>
        </div>

        {overviewQ.data?.contains_demo_data && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-violet-200 bg-violet-50/70 px-4 py-2.5 text-xs text-violet-900">
            <span>
              <strong>Demonstration Mode Active:</strong> {overviewQ.data.demo_notice}
            </span>
            <Badge tone="purple">Sample Dataset Flagged</Badge>
          </div>
        )}

        {(overviewQ.isError || analyticsQ.isError) && (
          <ErrorBanner message="Failed to load dashboard telemetry from backend API." />
        )}

        {overviewQ.isLoading || analyticsQ.isLoading ? (
          <LoadingState label="Aggregating supply chain KPIs and analytics..." />
        ) : (
          <>
            {/* 8 KPI Cards */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {kpiCards.map((kpi) => {
                const Icon = kpi.icon;
                return (
                  <Link key={kpi.label} href={kpi.href}>
                    <Card className="transition-all hover:border-[#6D5AE6]/40 hover:shadow-md">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-xs font-medium text-slate-500">{kpi.label}</div>
                          <div className="mt-1.5 text-2xl font-bold text-slate-900">{kpi.value}</div>
                        </div>
                        <div className={`flex h-11 w-11 items-center justify-center rounded-xl ${kpi.color}`}>
                          <Icon className="h-5 w-5" />
                        </div>
                      </div>
                    </Card>
                  </Link>
                );
              })}
            </div>

            {/* Critical Decision-Support Alerts */}
            <Card>
              <CardHeader
                title="Weather-Aware Decision Support Alerts"
                subtitle="Cross-domain risk recommendations requiring human approval before execution"
                action={
                  <Link href="/scenarios" className="text-xs font-semibold text-[#6D5AE6] hover:underline">
                    Open What-If Simulator →
                  </Link>
                }
              />
              {!alertsQ.data || alertsQ.data.length === 0 ? (
                <p className="text-xs text-slate-500">
                  No active alerts. Click &ldquo;Run Decision Engine&rdquo; to evaluate Open-Meteo route weather, ETA delays, and stockout risks.
                </p>
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {alertsQ.data.slice(0, 4).map((alert) => (
                    <div
                      key={alert.id}
                      className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-3.5"
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-slate-900">{alert.title}</span>
                          <Badge tone={statusTone(alert.severity)}>{alert.severity}</Badge>
                        </div>
                        <p className="mt-1.5 text-xs text-slate-600">{alert.message}</p>
                        {alert.recommended_action && (
                          <p className="mt-2 rounded-lg bg-white p-2 text-xs text-[#4F46E5] border border-indigo-100">
                            <strong>Suggested Action:</strong> {alert.recommended_action}
                          </p>
                        )}
                      </div>
                      {user?.permissions?.can_write && (
                        <div className="mt-3 flex justify-end gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => resolveAlertMutation.mutate({ id: alert.id, status: "acknowledged" })}
                          >
                            Acknowledge
                          </Button>
                          <Button
                            size="sm"
                            variant="primary"
                            onClick={() => resolveAlertMutation.mutate({ id: alert.id, status: "resolved" })}
                          >
                            <Check className="h-3.5 w-3.5" /> Approve & Resolve
                          </Button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {/* Charts Grid Row 1 */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Demand Trends" subtitle="Historical daily unit demand across selected window" />
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={analytics?.demand_trends || []}>
                      <defs>
                        <linearGradient id="demandFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#6D5AE6" stopOpacity={0.28} />
                          <stop offset="95%" stopColor="#6D5AE6" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Area type="monotone" dataKey="units" stroke="#6D5AE6" strokeWidth={2} fill="url(#demandFill)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="Inventory Distribution by Category" subtitle="Total valuation ($) across product categories" />
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics?.inventory_distribution || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="category" tick={{ fontSize: 10 }} interval={0} angle={-15} textAnchor="end" height={55} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="value" fill="#4F46E5" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>

            {/* Charts Grid Row 2 */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
              <Card>
                <CardHeader title="Shipment Status Distribution" subtitle="Active and completed shipments" />
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={analytics?.shipment_status_distribution || []}
                        dataKey="count"
                        nameKey="status"
                        innerRadius={45}
                        outerRadius={80}
                        paddingAngle={3}
                      >
                        {(analytics?.shipment_status_distribution || []).map((_, idx) => (
                          <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="Stockout Risk Distribution" subtitle="Products grouped by ML/cover risk tier" />
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics?.stockout_risk_distribution || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="risk_level" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#0EA5E9" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="Monthly Purchase Orders" subtitle="Procurement spend ($)" />
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics?.monthly_purchase_orders || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="total_amount" fill="#16A34A" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>

            {/* Charts Grid Row 3: Supplier Performance & Shipment Delay Trends */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Supplier SLA Performance" subtitle="On-time delivery % vs quality score" />
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics?.supplier_performance || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-15} textAnchor="end" height={55} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="on_time_rate" name="On-Time %" fill="#6D5AE6" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="quality_score" name="Quality" fill="#0EA5E9" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="Shipment ETA Variance Trends" subtitle="Expected delay hours across active shipments" />
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics?.shipment_delay_trends || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="shipment" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="expected_delay_hours" name="Delay (hrs)" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>

            {/* Operational Tables */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader
                  title="Low-Stock Products"
                  subtitle="Items at or below minimum threshold"
                  action={<Link href="/stockout" className="text-xs font-semibold text-[#6D5AE6]">View all →</Link>}
                />
                <div className="space-y-2">
                  {(analytics?.low_stock_products || []).map((p) => (
                    <Link
                      key={p.product_id}
                      href={`/inventory/${p.product_id}`}
                      className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs hover:border-[#6D5AE6]/40"
                    >
                      <div>
                        <span className="font-semibold text-slate-800">{p.name}</span>
                        <span className="ml-2 text-slate-400">{p.sku}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-slate-700">
                          {p.current_stock} / {p.minimum_stock}
                        </span>
                        <Badge tone={statusTone(p.risk_level)}>{p.risk_level}</Badge>
                      </div>
                    </Link>
                  ))}
                </div>
              </Card>

              <Card>
                <CardHeader
                  title="Shipments Requiring Attention"
                  subtitle="Delayed or elevated ETA variance"
                  action={<Link href="/shipments" className="text-xs font-semibold text-[#6D5AE6]">View all →</Link>}
                />
                <div className="space-y-2">
                  {(analytics?.shipments_requiring_attention || []).map((s) => (
                    <Link
                      key={s.shipment_id}
                      href={`/shipments/${s.shipment_id}`}
                      className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs hover:border-[#6D5AE6]/40"
                    >
                      <div>
                        <span className="font-semibold text-slate-800">{s.shipment_code}</span>
                        <span className="ml-2 text-slate-500">
                          {s.origin} → {s.destination}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-amber-700 font-medium">+{s.expected_delay_hours}h</span>
                        <Badge tone={statusTone(s.status)}>{s.status}</Badge>
                      </div>
                    </Link>
                  ))}
                </div>
              </Card>
            </div>

            {/* Recent Activities & Cached Weather */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Recent Platform Activities" subtitle="Audit-logged operational events" />
                <div className="space-y-2">
                  {(analytics?.recent_activities || []).map((act) => (
                    <div key={act.id} className="flex items-center justify-between border-b border-slate-100 py-2 text-xs last:border-0">
                      <span className="font-medium text-slate-700">
                        {act.action} <span className="text-slate-400">({act.entity_type} {act.entity_id || ""})</span>
                      </span>
                      <span className="text-slate-400">{formatDateTime(act.timestamp)}</span>
                    </div>
                  ))}
                </div>
              </Card>

              <Card>
                <CardHeader
                  title="Recent Weather Observations"
                  subtitle="Cached Open-Meteo hub readings"
                  action={<Link href="/weather" className="text-xs font-semibold text-[#6D5AE6]">Weather hub →</Link>}
                />
                {(analytics?.weather_overview || []).length === 0 ? (
                  <p className="text-xs text-slate-500">
                    Open the Weather Intelligence page to fetch live Open-Meteo conditions for warehouse hubs.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {(analytics?.weather_overview || []).slice(0, 5).map((w, idx) => (
                      <div key={idx} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs">
                        <span className="font-semibold text-slate-800">{w.location}</span>
                        <span className="text-slate-600">
                          {w.temperature_c}°C · {w.condition} · Rain {w.precipitation_mm}mm · Wind {w.wind_speed_kmh} km/h
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
