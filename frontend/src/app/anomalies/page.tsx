"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CheckCircle } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  ErrorBanner,
  Input,
  LoadingState,
  Modal,
  Select,
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatDateTime } from "@/lib/utils";

interface AnomalyRow {
  id: number;
  anomaly_code: string;
  entity_type: string;
  entity_label: string;
  anomaly_type: string;
  detected_value: number;
  expected_range: string;
  anomaly_score: number;
  severity: string;
  detected_at: string;
  explanation: string;
  status: string;
  resolution_comments?: string | null;
}

export default function AnomaliesPage() {
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();

  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<AnomalyRow | null>(null);
  const [nextStatus, setNextStatus] = useState("investigated");
  const [comments, setComments] = useState("");

  const listQ = useQuery({
    queryKey: ["anomalies-list", statusFilter],
    queryFn: () =>
      apiRequest<AnomalyRow[]>(
        `/anomalies${statusFilter ? `?status=${statusFilter}` : ""}`
      ),
  });

  const detectMut = useMutation({
    mutationFn: () => apiRequest("/anomalies/detect", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["anomalies-list"] }),
  });

  const updateMut = useMutation({
    mutationFn: () =>
      apiRequest(`/anomalies/${selected?.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus, comments }),
      }),
    onSuccess: () => {
      setSelected(null);
      setComments("");
      queryClient.invalidateQueries({ queryKey: ["anomalies-list"] });
    },
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Anomaly Detection</h1>
            <p className="text-sm text-slate-500">
              Unsupervised Isolation Forest detection across demand spikes, transit duration, and supplier SLAs
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-40">
              <option value="">All Statuses</option>
              <option value="open">Open</option>
              <option value="investigated">Investigated</option>
              <option value="resolved">Resolved</option>
            </Select>
            {canWrite && (
              <Button onClick={() => detectMut.mutate()} loading={detectMut.isPending}>
                <Activity className="h-4 w-4" /> Run Isolation Forest
              </Button>
            )}
          </div>
        </div>

        {listQ.isError && <ErrorBanner message="Unable to load anomaly records." />}
        {listQ.isLoading ? (
          <LoadingState />
        ) : !listQ.data || listQ.data.length === 0 ? (
          <Card>
            <p className="py-6 text-center text-sm text-slate-500">
              No anomalies recorded yet. Click &ldquo;Run Isolation Forest&rdquo; to scan operational data.
            </p>
          </Card>
        ) : (
          <Card className="overflow-hidden p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Anomaly ID</th>
                    <th className="px-4 py-3">Entity</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Observed / Expected</th>
                    <th className="px-4 py-3">Severity</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Explanation</th>
                    <th className="px-4 py-3 text-right">Review</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {listQ.data.map((a) => (
                    <tr key={a.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3 text-xs font-semibold text-slate-900">
                        {a.anomaly_code}
                        <div className="font-normal text-slate-400">{formatDateTime(a.detected_at)}</div>
                      </td>
                      <td className="px-4 py-3 text-xs font-medium text-slate-800">{a.entity_label}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">{a.anomaly_type}</td>
                      <td className="px-4 py-3 text-xs">
                        <span className="font-semibold text-slate-900">{a.detected_value}</span>
                        <div className="text-slate-400">Expected: {a.expected_range}</div>
                      </td>
                      <td className="px-4 py-3"><Badge tone={statusTone(a.severity)}>{a.severity}</Badge></td>
                      <td className="px-4 py-3"><Badge tone={statusTone(a.status)}>{a.status}</Badge></td>
                      <td className="px-4 py-3 text-xs text-slate-600 max-w-xs">{a.explanation}</td>
                      <td className="px-4 py-3 text-right">
                        {canWrite && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setSelected(a);
                              setNextStatus(a.status === "open" ? "investigated" : "resolved");
                              setComments(a.resolution_comments || "");
                            }}
                          >
                            <CheckCircle className="h-3.5 w-3.5" /> Review
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>

      <Modal open={Boolean(selected)} onClose={() => setSelected(null)} title={`Review ${selected?.anomaly_code}`}>
        <div className="space-y-4">
          <p className="text-xs text-slate-600">{selected?.explanation}</p>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Status</label>
            <Select value={nextStatus} onChange={(e) => setNextStatus(e.target.value)}>
              <option value="open">Open</option>
              <option value="investigated">Investigated</option>
              <option value="resolved">Resolved</option>
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Investigation Comments</label>
            <Input
              value={comments}
              onChange={(e) => setComments(e.target.value)}
              placeholder="Document root cause or mitigation..."
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setSelected(null)}>Cancel</Button>
            <Button onClick={() => updateMut.mutate()} loading={updateMut.isPending}>Save Review</Button>
          </div>
        </div>
      </Modal>
    </AppShell>
  );
}
