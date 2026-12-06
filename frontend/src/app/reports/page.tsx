"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  Button,
  Card,
  CardHeader,
  Input,
  LoadingState,
  Select,
} from "@/components/ui/primitives";
import { apiRequest, downloadFileFromApi } from "@/lib/api";

const REPORT_TYPES = [
  { value: "inventory", label: "Inventory Report" },
  { value: "demand", label: "Demand Forecast / Sales Report" },
  { value: "stockout", label: "Stockout Risk Report" },
  { value: "shipments", label: "Shipment Performance Report" },
  { value: "suppliers", label: "Supplier Performance Report" },
  { value: "weather", label: "Weather Impact Report" },
  { value: "anomalies", label: "Anomaly Report" },
  { value: "overall", label: "Overall Operational Performance" },
];

export default function ReportsPage() {
  const [reportType, setReportType] = useState("inventory");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const qs = new URLSearchParams({
    report_type: reportType,
    ...(startDate ? { start_date: startDate } : {}),
    ...(endDate ? { end_date: endDate } : {}),
  }).toString();

  const reportQ = useQuery({
    queryKey: ["report-preview", qs],
    queryFn: () =>
      apiRequest<{
        title: string;
        generated_at: string;
        row_count: number;
        columns: string[];
        rows: Array<Array<string | number>>;
      }>(`/reports?${qs}`),
  });

  const rep = reportQ.data;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Reports & Analytics</h1>
            <p className="text-sm text-slate-500">
              Generate live operational reports and export as CSV or formatted PDF
            </p>
          </div>
          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={() =>
                downloadFileFromApi(
                  `/reports/export?${qs}&format=csv`,
                  `supplymind_${reportType}_report.csv`
                )
              }
            >
              <FileSpreadsheet className="h-4 w-4" /> Export CSV
            </Button>
            <Button
              onClick={() =>
                downloadFileFromApi(
                  `/reports/export?${qs}&format=pdf`,
                  `supplymind_${reportType}_report.pdf`
                )
              }
            >
              <FileText className="h-4 w-4" /> Export PDF
            </Button>
          </div>
        </div>

        <Card>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Report Type</label>
              <Select value={reportType} onChange={(e) => setReportType(e.target.value)}>
                {REPORT_TYPES.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Start Date</label>
              <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">End Date</label>
              <Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
            </div>
          </div>
        </Card>

        {reportQ.isLoading || !rep ? (
          <LoadingState label="Generating report from PostgreSQL data..." />
        ) : (
          <Card className="overflow-hidden p-0">
            <div className="flex items-center justify-between border-b border-slate-100 p-5">
              <CardHeader title={rep.title} subtitle={`${rep.row_count} records matched`} />
              <Download className="h-4 w-4 text-slate-400" />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
                  <tr>
                    {rep.columns.map((c) => (
                      <th key={c} className="px-4 py-3">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rep.rows.slice(0, 80).map((row, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/70">
                      {row.map((cell, ci) => (
                        <td key={ci} className="px-4 py-2.5 text-slate-700">
                          {String(cell)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
