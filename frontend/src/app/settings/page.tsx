"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Save, Shield } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  Input,
  SuccessBanner,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatDateTime } from "@/lib/utils";

export default function SettingsPage() {
  const { user, hydrate } = useAuthStore();
  const queryClient = useQueryClient();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [department, setDepartment] = useState(user?.department || "");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [reseedOpen, setReseedOpen] = useState(false);

  const modelsQ = useQuery({
    queryKey: ["model-registry-status"],
    queryFn: () =>
      apiRequest<{
        models: Array<{
          id: number;
          model_name: string;
          algorithm: string;
          version: string;
          training_status: string;
          metrics: Record<string, unknown>;
          trained_at?: string | null;
        }>;
      }>("/models/status"),
  });

  const saveProfileMut = useMutation({
    mutationFn: () =>
      apiRequest("/auth/me", {
        method: "PUT",
        body: JSON.stringify({ full_name: fullName, department }),
      }),
    onSuccess: async () => {
      await hydrate();
      setSavedMsg("Profile settings updated.");
    },
  });

  const reseedMut = useMutation({
    mutationFn: () => apiRequest<{ message: string }>("/system/reseed-demo", { method: "POST" }),
    onSuccess: (res) => {
      setReseedOpen(false);
      setSavedMsg(res.message);
      queryClient.invalidateQueries();
    },
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Account & Platform Settings</h1>
          <p className="text-sm text-slate-500">
            Profile preferences, RBAC permissions, ML model registry status, and demonstration dataset controls
          </p>
        </div>

        {savedMsg && <SuccessBanner message={savedMsg} />}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader title="User Profile" subtitle={`Role: ${user?.role}`} />
            <div className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Full Name</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Department</label>
                <Input value={department} onChange={(e) => setDepartment(e.target.value)} />
              </div>
              <Button onClick={() => saveProfileMut.mutate()} loading={saveProfileMut.isPending}>
                <Save className="h-4 w-4" /> Save Profile
              </Button>
            </div>
          </Card>

          <Card>
            <CardHeader title="Access Control & Demonstration Data" subtitle="Role-based security & sample dataset reset" />
            <div className="space-y-3 text-xs text-slate-600">
              <div className="flex items-center gap-2">
                <Shield className="h-4 w-4 text-[#6D5AE6]" />
                <span>Assigned Role:</span>
                <Badge tone="purple">{user?.role}</Badge>
              </div>
              <div>
                Permitted Modules:{" "}
                <span className="font-medium text-slate-800">
                  {(user?.permissions?.modules || []).join(", ")}
                </span>
              </div>
              {user?.role === "Admin" && (
                <div className="pt-3 border-t border-slate-100">
                  <Button variant="outline" onClick={() => setReseedOpen(true)}>
                    <RefreshCw className="h-4 w-4" /> Reset & Reseed Demo Data
                  </Button>
                </div>
              )}
            </div>
          </Card>
        </div>

        <Card>
          <CardHeader title="ML Model Registry" subtitle="Persisted Joblib models and validation metrics" />
          {!modelsQ.data?.models.length ? (
            <p className="text-xs text-slate-500">
              No ML models trained yet. Visit Demand Forecasting, Stockout Prediction, Shipments, Supplier Risk, or Anomaly Detection to train models.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Model</th>
                    <th className="px-4 py-3">Algorithm</th>
                    <th className="px-4 py-3">Version</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Trained At</th>
                    <th className="px-4 py-3">Metrics</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {modelsQ.data.models.map((m) => (
                    <tr key={m.id}>
                      <td className="px-4 py-2.5 font-semibold text-slate-800">{m.model_name}</td>
                      <td className="px-4 py-2.5">{m.algorithm}</td>
                      <td className="px-4 py-2.5">{m.version}</td>
                      <td className="px-4 py-2.5"><Badge tone="success">{m.training_status}</Badge></td>
                      <td className="px-4 py-2.5">{formatDateTime(m.trained_at)}</td>
                      <td className="px-4 py-2.5 font-mono text-[11px]">{JSON.stringify(m.metrics)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      <ConfirmDialog
        open={reseedOpen}
        title="Reset & Reseed Demonstration Data"
        description="This will remove existing demo-flagged records and regenerate the reproducible 110-product, 24-supplier, 115-shipment demonstration dataset."
        confirmLabel="Reseed Demo Data"
        onConfirm={() => reseedMut.mutate()}
        onCancel={() => setReseedOpen(false)}
        loading={reseedMut.isPending}
      />
    </AppShell>
  );
}
