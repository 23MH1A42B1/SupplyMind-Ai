"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Bot,
  Boxes,
  CloudRain,
  FileBarChart,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldAlert,
  TrendingUp,
  Truck,
  Users,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { cn } from "@/lib/utils";
import { Badge, Button, LoadingState, statusTone } from "@/components/ui/primitives";

export const NAV_ITEMS = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard, module: "dashboard" },
  { label: "Inventory", href: "/inventory", icon: Boxes, module: "inventory" },
  { label: "Demand Forecasting", href: "/demand", icon: TrendingUp, module: "demand" },
  { label: "Stockout Prediction", href: "/stockout", icon: AlertTriangle, module: "stockout" },
  { label: "Shipments", href: "/shipments", icon: Truck, module: "shipments" },
  { label: "Weather Intelligence", href: "/weather", icon: CloudRain, module: "weather" },
  { label: "Supplier Management", href: "/suppliers", icon: Users, module: "suppliers" },
  { label: "Supplier Risk", href: "/supplier-risk", icon: ShieldAlert, module: "supplier_risk" },
  { label: "Anomaly Detection", href: "/anomalies", icon: Activity, module: "anomalies" },
  { label: "What-If Simulator", href: "/scenarios", icon: FlaskConical, module: "scenarios" },
  { label: "AI Assistant", href: "/assistant", icon: Bot, module: "assistant" },
  { label: "Reports & Analytics", href: "/reports", icon: FileBarChart, module: "reports" },
  { label: "Settings", href: "/settings", icon: Settings, module: "dashboard" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, isHydrated, clearSession } = useAuthStore();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [evaluating, setEvaluating] = useState(false);

  useEffect(() => {
    if (isHydrated && !user) {
      router.replace("/login");
    }
  }, [isHydrated, user, router]);

  const { data: weatherSummary } = useQuery({
    queryKey: ["topbar-weather"],
    queryFn: () =>
      apiRequest<{
        status: string;
        is_stale: boolean;
        location_name: string;
        current?: { temperature_c: number; condition_label: string; wind_speed_kmh: number } | null;
      }>("/weather/current?lat=51.9244&lon=4.4777&location_name=Rotterdam"),
    enabled: Boolean(user),
    staleTime: 120_000,
  });

  const { data: alerts } = useQuery({
    queryKey: ["topbar-alerts"],
    queryFn: () =>
      apiRequest<
        Array<{
          id: number;
          title: string;
          severity: string;
          message: string;
          status: string;
        }>
      >("/dashboard/alerts?status=active"),
    enabled: Boolean(user),
  });

  if (!isHydrated || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-6">
        <div className="w-full max-w-md">
          <LoadingState label="Verifying SupplyMind AI session..." />
        </div>
      </div>
    );
  }

  const allowedModules = new Set(user.permissions?.modules || []);
  const hasFull = allowedModules.has("*");

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchTerm.trim();
    if (!q) return;
    if (q.toUpperCase().startsWith("SHP-")) {
      router.push(`/shipments?search=${encodeURIComponent(q)}`);
    } else if (q.toUpperCase().startsWith("SUP-")) {
      router.push(`/suppliers?search=${encodeURIComponent(q)}`);
    } else {
      router.push(`/inventory?search=${encodeURIComponent(q)}`);
    }
  };

  const handleLogout = async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      // proceed with local logout
    }
    clearSession();
    router.replace("/login");
  };

  const runDecisionEvaluation = async () => {
    setEvaluating(true);
    try {
      await apiRequest("/dashboard/evaluate-decisions", { method: "POST" });
      await queryClient.invalidateQueries({ queryKey: ["topbar-alerts"] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
    } finally {
      setEvaluating(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:translate-x-0",
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-100 px-5">
          <Link href="/dashboard" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#6D5AE6] to-[#4F46E5] text-white shadow-sm">
              <BarChart3 className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-900">
                SupplyMind AI
              </div>
              <div className="text-[10px] font-medium text-[#6D5AE6]">
                Predict. Understand. Optimize.
              </div>
            </div>
          </Link>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href || pathname.startsWith(`${item.href}/`);
            const permitted = hasFull || allowedModules.has(item.module);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setSidebarOpen(false)}
                className={cn(
                  "flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-violet-50 text-[#6D5AE6]"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900",
                  !permitted && "opacity-50"
                )}
              >
                <span className="flex items-center gap-2.5">
                  <Icon
                    className={cn(
                      "h-4 w-4 shrink-0",
                      active ? "text-[#6D5AE6]" : "text-slate-400"
                    )}
                  />
                  {item.label}
                </span>
                {!permitted && (
                  <span className="text-[10px] text-slate-400">Locked</span>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-100 p-4">
          <div className="rounded-xl bg-slate-50 p-3">
            <div className="text-xs font-semibold text-slate-800 truncate">
              {user.full_name}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500 truncate">
              {user.email}
            </div>
            <div className="mt-2 flex items-center justify-between">
              <Badge tone="purple">{user.role}</Badge>
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-[#DC2626]"
                title="Sign out"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navbar */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-4 backdrop-blur-xs sm:px-6">
          <div className="flex flex-1 items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>

            <form
              onSubmit={handleSearchSubmit}
              className="relative hidden max-w-md flex-1 sm:block"
            >
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search SKU, product, SHP-1001, SUP-1001..."
                className="h-9 w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-[#6D5AE6] focus:bg-white focus:outline-none"
              />
            </form>
          </div>

          <div className="flex items-center gap-3">
            {/* Weather Summary Pill */}
            <Link
              href="/weather"
              className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs hover:bg-slate-100 md:flex"
            >
              <CloudRain className="h-4 w-4 text-[#0EA5E9]" />
              {weatherSummary?.current ? (
                <span>
                  <span className="font-semibold text-slate-800">
                    {weatherSummary.location_name}: {weatherSummary.current.temperature_c}°C
                  </span>{" "}
                  <span className="text-slate-500">
                    · {weatherSummary.current.condition_label}
                  </span>
                  {weatherSummary.is_stale && (
                    <span className="ml-1.5 text-amber-600">(Cached)</span>
                  )}
                </span>
              ) : (
                <span className="text-slate-500">Weather: Open-Meteo</span>
              )}
            </Link>

            {/* Notification Center */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {(alerts?.length || 0) > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#DC2626] px-1 text-[10px] font-bold text-white">
                    {alerts!.length}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-4 shadow-xl sm:w-96">
                  <div className="mb-3 flex items-center justify-between">
                    <span className="text-sm font-semibold text-slate-900">
                      Intelligence Alerts ({alerts?.length || 0})
                    </span>
                    {user.permissions?.can_write && (
                      <Button
                        size="sm"
                        variant="outline"
                        loading={evaluating}
                        onClick={runDecisionEvaluation}
                      >
                        Scan Risks
                      </Button>
                    )}
                  </div>
                  <div className="max-h-72 space-y-2.5 overflow-y-auto">
                    {!alerts || alerts.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-500">
                        No active alerts. Click &ldquo;Scan Risks&rdquo; to run the Weather-Aware Decision Engine.
                      </p>
                    ) : (
                      alerts.slice(0, 6).map((a) => (
                        <div
                          key={a.id}
                          className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-800">{a.title}</span>
                            <Badge tone={statusTone(a.severity)}>{a.severity}</Badge>
                          </div>
                          <p className="mt-1 text-slate-600">{a.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Profile Link */}
            <Link
              href="/settings"
              className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#6D5AE6] text-[11px] font-bold text-white">
                {user.full_name.slice(0, 1).toUpperCase()}
              </span>
              <span className="hidden sm:inline">{user.full_name.split(" ")[0]}</span>
            </Link>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
