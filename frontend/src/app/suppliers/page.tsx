"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Edit3, Eye, Plus, Search, Trash2 } from "lucide-react";
import { z } from "zod";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  ErrorBanner,
  Input,
  LoadingState,
  Modal,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { supplierSchema } from "@/lib/schemas";

type SupplierForm = z.infer<typeof supplierSchema>;

interface SupplierRow {
  id: number;
  supplier_code: string;
  name: string;
  contact_person?: string;
  email?: string;
  phone?: string;
  city?: string;
  country?: string;
  avg_delivery_time_days: number;
  on_time_delivery_rate: number;
  order_fulfillment_rate: number;
  historical_delays: number;
  quality_score: number;
  status: string;
  is_demo: boolean;
}

function SuppliersPageContent() {
  const sp = useSearchParams();
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();

  const [search, setSearch] = useState(sp.get("search") || "");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<SupplierRow | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<SupplierRow | null>(null);
  const [formErr, setFormErr] = useState<string | null>(null);

  useEffect(() => {
    const q = sp.get("search");
    if (q) setSearch(q);
  }, [sp]);

  const listQ = useQuery({
    queryKey: ["suppliers-list", search],
    queryFn: () =>
      apiRequest<{ items: SupplierRow[]; total: number }>(
        `/suppliers?page=1&page_size=50${search ? `&search=${encodeURIComponent(search)}` : ""}`
      ),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<SupplierForm>({
    resolver: zodResolver(supplierSchema),
  });

  const openCreate = () => {
    setEditing(null);
    setFormErr(null);
    reset({
      supplier_code: "",
      name: "",
      contact_person: "",
      email: "",
      phone: "",
      city: "",
      country: "",
      avg_delivery_time_days: 5,
      on_time_delivery_rate: 94,
      order_fulfillment_rate: 96,
      quality_score: 92,
      historical_delays: 0,
    });
    setModalOpen(true);
  };

  const openEdit = (s: SupplierRow) => {
    setEditing(s);
    setFormErr(null);
    reset({
      supplier_code: s.supplier_code,
      name: s.name,
      contact_person: s.contact_person || "",
      email: s.email || "",
      phone: s.phone || "",
      city: s.city || "",
      country: s.country || "",
      avg_delivery_time_days: s.avg_delivery_time_days,
      on_time_delivery_rate: s.on_time_delivery_rate,
      order_fulfillment_rate: s.order_fulfillment_rate,
      quality_score: s.quality_score,
      historical_delays: s.historical_delays,
    });
    setModalOpen(true);
  };

  const onSubmit = async (values: SupplierForm) => {
    setFormErr(null);
    try {
      if (editing) {
        await apiRequest(`/suppliers/${editing.id}`, {
          method: "PUT",
          body: JSON.stringify(values),
        });
      } else {
        await apiRequest("/suppliers", {
          method: "POST",
          body: JSON.stringify(values),
        });
      }
      setModalOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["suppliers-list"] });
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : "Failed to save supplier");
    }
  };

  const deleteMut = useMutation({
    mutationFn: (id: number) => apiRequest(`/suppliers/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setDeleteTarget(null);
      queryClient.invalidateQueries({ queryKey: ["suppliers-list"] });
    },
  });

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Supplier Management</h1>
            <p className="text-sm text-slate-500">
              Vendor directory, lead times, on-time SLA rates, and fulfillment tracking
            </p>
          </div>
          {canWrite && (
            <Button onClick={openCreate}>
              <Plus className="h-4 w-4" /> Add Supplier
            </Button>
          )}
        </div>

        <Card>
          <div className="relative max-w-md">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search supplier name, code, or country..."
              className="pl-9"
            />
          </div>
        </Card>

        {listQ.isError && <ErrorBanner message="Failed to load suppliers." />}
        {listQ.isLoading ? (
          <LoadingState />
        ) : (
          <Card className="overflow-hidden p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Supplier</th>
                    <th className="px-4 py-3">Location</th>
                    <th className="px-4 py-3 text-right">Lead Time</th>
                    <th className="px-4 py-3 text-right">On-Time %</th>
                    <th className="px-4 py-3 text-right">Fulfillment %</th>
                    <th className="px-4 py-3 text-right">Quality</th>
                    <th className="px-4 py-3 text-right">Delays</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(listQ.data?.items || []).map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <Link
                          href={`/suppliers/${s.id}`}
                          className="font-semibold text-[#4F46E5] hover:underline"
                        >
                          {s.name}
                        </Link>
                        <div className="flex items-center gap-2 text-xs text-slate-400">
                          <span>{s.supplier_code}</span>
                          {s.is_demo && <Badge tone="neutral">Demo</Badge>}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {s.city}, {s.country}
                      </td>
                      <td className="px-4 py-3 text-right">{s.avg_delivery_time_days}d</td>
                      <td className="px-4 py-3 text-right font-medium">{s.on_time_delivery_rate}%</td>
                      <td className="px-4 py-3 text-right">{s.order_fulfillment_rate}%</td>
                      <td className="px-4 py-3 text-right">{s.quality_score}/100</td>
                      <td className="px-4 py-3 text-right">
                        <Badge tone={s.historical_delays >= 5 ? "danger" : "neutral"}>
                          {s.historical_delays}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <Link href={`/suppliers/${s.id}`} className="p-1.5 text-slate-500 hover:text-slate-900">
                            <Eye className="h-4 w-4" />
                          </Link>
                          {canWrite && (
                            <>
                              <button onClick={() => openEdit(s)} className="p-1.5 text-slate-500 hover:text-[#6D5AE6]">
                                <Edit3 className="h-4 w-4" />
                              </button>
                              <button onClick={() => setDeleteTarget(s)} className="p-1.5 text-slate-500 hover:text-[#DC2626]">
                                <Trash2 className="h-4 w-4" />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? `Edit ${editing.name}` : "Add Supplier"}>
        {formErr && <div className="mb-3"><ErrorBanner message={formErr} /></div>}
        <form onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Supplier Code</label>
            <Input disabled={Boolean(editing)} {...register("supplier_code")} />
            {errors.supplier_code && <p className="mt-1 text-xs text-[#DC2626]">{errors.supplier_code.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Company Name</label>
            <Input {...register("name")} />
            {errors.name && <p className="mt-1 text-xs text-[#DC2626]">{errors.name.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Contact Person</label>
            <Input {...register("contact_person")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Email</label>
            <Input {...register("email")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">City</label>
            <Input {...register("city")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Country</label>
            <Input {...register("country")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Avg Lead Time (Days)</label>
            <Input type="number" step="0.1" {...register("avg_delivery_time_days")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">On-Time Rate (%)</label>
            <Input type="number" step="0.1" {...register("on_time_delivery_rate")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Fulfillment Rate (%)</label>
            <Input type="number" step="0.1" {...register("order_fulfillment_rate")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Quality Score (0-100)</label>
            <Input type="number" step="0.1" {...register("quality_score")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Historical Delays</label>
            <Input type="number" {...register("historical_delays")} />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" loading={isSubmitting}>{editing ? "Save Changes" : "Create Supplier"}</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Supplier"
        description={`Delete ${deleteTarget?.name} (${deleteTarget?.supplier_code})?`}
        confirmLabel="Delete"
        onConfirm={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
        onCancel={() => setDeleteTarget(null)}
        loading={deleteMut.isPending}
      />
    </AppShell>
  );
}

export default function SuppliersPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading suppliers..." />}>
      <SuppliersPageContent />
    </Suspense>
  );
}
