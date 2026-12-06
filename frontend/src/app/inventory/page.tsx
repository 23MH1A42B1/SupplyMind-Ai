"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Edit3, Eye, FolderPlus, Plus, Search, Trash2 } from "lucide-react";
import { z } from "zod";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBanner,
  Input,
  LoadingState,
  Modal,
  Select,
  statusTone,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { productSchema } from "@/lib/schemas";
import { formatCurrency, formatNumber } from "@/lib/utils";

type ProductForm = z.infer<typeof productSchema>;

interface InventoryItem {
  id: number;
  sku: string;
  name: string;
  category_id: number;
  category_name: string;
  warehouse_id: number;
  warehouse_code: string;
  warehouse_name: string;
  supplier_id?: number;
  supplier_name?: string;
  unit_price: number;
  current_stock: number;
  minimum_stock: number;
  reorder_quantity: number;
  maximum_stock: number;
  inventory_value: number;
  stock_status: string;
  lead_time_days: number;
  is_demo: boolean;
}

function InventoryPageContent() {
  const sp = useSearchParams();
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(user?.permissions?.can_write);
  const queryClient = useQueryClient();

  const [search, setSearch] = useState(sp.get("search") || "");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [warehouseFilter, setWarehouseFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState("desc");
  const [page, setPage] = useState(1);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<InventoryItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<InventoryItem | null>(null);
  const [catModalOpen, setCatModalOpen] = useState(false);
  const [newCatName, setNewCatName] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    const q = sp.get("search");
    if (q) setSearch(q);
  }, [sp]);

  const optionsQ = useQuery({
    queryKey: ["inventory-options"],
    queryFn: () =>
      apiRequest<{
        categories: Array<{ id: number; name: string }>;
        warehouses: Array<{ id: number; code: string; name: string }>;
        suppliers: Array<{ id: number; name: string }>;
      }>("/inventory/meta/options"),
  });

  const queryStr = new URLSearchParams({
    page: String(page),
    page_size: "15",
    sort_by: sortBy,
    sort_dir: sortDir,
    ...(search ? { search } : {}),
    ...(categoryFilter ? { category_id: categoryFilter } : {}),
    ...(warehouseFilter ? { warehouse_id: warehouseFilter } : {}),
    ...(statusFilter ? { stock_status: statusFilter } : {}),
  }).toString();

  const listQ = useQuery({
    queryKey: ["inventory-list", queryStr],
    queryFn: () =>
      apiRequest<{ items: InventoryItem[]; total: number; page: number; page_size: number }>(
        `/inventory?${queryStr}`
      ),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ProductForm>({
    resolver: zodResolver(productSchema),
  });

  const openCreateModal = () => {
    setEditingItem(null);
    setFormError(null);
    reset({
      sku: "",
      name: "",
      description: "",
      category_id: optionsQ.data?.categories[0]?.id || 1,
      supplier_id: optionsQ.data?.suppliers[0]?.id || 1,
      warehouse_id: optionsQ.data?.warehouses[0]?.id || 1,
      unit_price: 99,
      current_stock: 100,
      minimum_stock: 20,
      reorder_quantity: 80,
      maximum_stock: 600,
      lead_time_days: 7,
    });
    setModalOpen(true);
  };

  const openEditModal = (item: InventoryItem) => {
    setEditingItem(item);
    setFormError(null);
    reset({
      sku: item.sku,
      name: item.name,
      description: "",
      category_id: item.category_id,
      supplier_id: item.supplier_id || optionsQ.data?.suppliers[0]?.id || 1,
      warehouse_id: item.warehouse_id,
      unit_price: item.unit_price,
      current_stock: item.current_stock,
      minimum_stock: item.minimum_stock,
      reorder_quantity: item.reorder_quantity,
      maximum_stock: item.maximum_stock,
      lead_time_days: item.lead_time_days,
    });
    setModalOpen(true);
  };

  const onSubmit = async (values: ProductForm) => {
    setFormError(null);
    try {
      if (editingItem) {
        await apiRequest(`/inventory/${editingItem.id}`, {
          method: "PUT",
          body: JSON.stringify(values),
        });
      } else {
        await apiRequest("/inventory", {
          method: "POST",
          body: JSON.stringify(values),
        });
      }
      setModalOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["inventory-list"] });
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to save product");
    }
  };

  const deleteMut = useMutation({
    mutationFn: (id: number) => apiRequest(`/inventory/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setDeleteTarget(null);
      queryClient.invalidateQueries({ queryKey: ["inventory-list"] });
    },
  });

  const createCatMut = useMutation({
    mutationFn: () =>
      apiRequest("/inventory/categories", {
        method: "POST",
        body: JSON.stringify({ name: newCatName }),
      }),
    onSuccess: () => {
      setNewCatName("");
      setCatModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["inventory-options"] });
    },
  });

  const totalPages = Math.max(1, Math.ceil((listQ.data?.total || 0) / 15));

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Inventory Management</h1>
            <p className="text-sm text-slate-500">
              Multi-warehouse SKU catalog, reorder thresholds, valuations, and movement history
            </p>
          </div>
          {canWrite && (
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => setCatModalOpen(true)}>
                <FolderPlus className="h-4 w-4" /> New Category
              </Button>
              <Button onClick={openCreateModal}>
                <Plus className="h-4 w-4" /> Add Product
              </Button>
            </div>
          )}
        </div>

        {/* Filters Bar */}
        <Card>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search SKU or name..."
                className="pl-9"
              />
            </div>
            <Select
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Categories</option>
              {optionsQ.data?.categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
            <Select
              value={warehouseFilter}
              onChange={(e) => {
                setWarehouseFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Warehouses</option>
              {optionsQ.data?.warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.code} — {w.name}
                </option>
              ))}
            </Select>
            <Select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Stock Statuses</option>
              <option value="In Stock">In Stock</option>
              <option value="Low Stock">Low Stock</option>
              <option value="Out of Stock">Out of Stock</option>
              <option value="Overstocked">Overstocked</option>
            </Select>
            <div className="flex gap-2">
              <Select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
                <option value="created_at">Sort: Created</option>
                <option value="name">Sort: Name</option>
                <option value="current_stock">Sort: Stock</option>
                <option value="unit_price">Sort: Price</option>
              </Select>
              <Button
                variant="outline"
                onClick={() => setSortDir((d) => (d === "asc" ? "desc" : "asc"))}
              >
                {sortDir === "asc" ? "↑" : "↓"}
              </Button>
            </div>
          </div>
        </Card>

        {listQ.isError && <ErrorBanner message="Unable to load inventory records." />}
        {listQ.isLoading ? (
          <LoadingState />
        ) : !listQ.data || listQ.data.items.length === 0 ? (
          <EmptyState
            title="No matching inventory products"
            description="Adjust your search or filters, or add a new SKU to the catalog."
          />
        ) : (
          <Card className="overflow-hidden p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">SKU / Product</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Warehouse</th>
                    <th className="px-4 py-3 text-right">Stock / Min</th>
                    <th className="px-4 py-3 text-right">Unit Price</th>
                    <th className="px-4 py-3 text-right">Value</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {listQ.data.items.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <Link
                          href={`/inventory/${item.id}`}
                          className="font-semibold text-[#4F46E5] hover:underline"
                        >
                          {item.name}
                        </Link>
                        <div className="flex items-center gap-2 text-xs text-slate-400">
                          <span>{item.sku}</span>
                          {item.is_demo && <Badge tone="neutral">Demo</Badge>}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">{item.category_name}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">{item.warehouse_code}</td>
                      <td className="px-4 py-3 text-right font-medium">
                        {formatNumber(item.current_stock)}{" "}
                        <span className="text-xs text-slate-400">/ {item.minimum_stock}</span>
                      </td>
                      <td className="px-4 py-3 text-right">{formatCurrency(item.unit_price)}</td>
                      <td className="px-4 py-3 text-right font-medium">
                        {formatCurrency(item.inventory_value)}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={statusTone(item.stock_status)}>{item.stock_status}</Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <Link
                            href={`/inventory/${item.id}`}
                            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                            title="View details"
                          >
                            <Eye className="h-4 w-4" />
                          </Link>
                          {canWrite && (
                            <>
                              <button
                                onClick={() => openEditModal(item)}
                                className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-[#6D5AE6]"
                                title="Edit product"
                              >
                                <Edit3 className="h-4 w-4" />
                              </button>
                              <button
                                onClick={() => setDeleteTarget(item)}
                                className="rounded-md p-1.5 text-slate-500 hover:bg-red-50 hover:text-[#DC2626]"
                                title="Delete product"
                              >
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

            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
              <span>
                Showing page {page} of {totalPages} ({listQ.data.total} products)
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          </Card>
        )}
      </div>

      {/* Add / Edit Product Modal */}
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingItem ? `Edit ${editingItem.sku}` : "Add New Product"}
      >
        {formError && (
          <div className="mb-3">
            <ErrorBanner message={formError} />
          </div>
        )}
        <form onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">SKU</label>
            <Input disabled={Boolean(editingItem)} {...register("sku")} />
            {errors.sku && <p className="mt-1 text-xs text-[#DC2626]">{errors.sku.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Product Name</label>
            <Input {...register("name")} />
            {errors.name && <p className="mt-1 text-xs text-[#DC2626]">{errors.name.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Category</label>
            <Select {...register("category_id")}>
              {optionsQ.data?.categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Warehouse</label>
            <Select {...register("warehouse_id")}>
              {optionsQ.data?.warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.code} — {w.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Supplier</label>
            <Select {...register("supplier_id")}>
              {optionsQ.data?.suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Unit Price ($)</label>
            <Input type="number" step="0.01" {...register("unit_price")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Current Stock</label>
            <Input type="number" {...register("current_stock")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Minimum Stock</label>
            <Input type="number" {...register("minimum_stock")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Reorder Quantity</label>
            <Input type="number" {...register("reorder_quantity")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Maximum Stock</label>
            <Input type="number" {...register("maximum_stock")} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Lead Time (Days)</label>
            <Input type="number" {...register("lead_time_days")} />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={isSubmitting}>
              {editingItem ? "Save Changes" : "Create Product"}
            </Button>
          </div>
        </form>
      </Modal>

      <Modal open={catModalOpen} onClose={() => setCatModalOpen(false)} title="Create Category">
        <div className="space-y-4">
          <Input
            value={newCatName}
            onChange={(e) => setNewCatName(e.target.value)}
            placeholder="Category name (e.g. Thermal Sensors)"
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setCatModalOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => createCatMut.mutate()} loading={createCatMut.isPending}>
              Add Category
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Product"
        description={`Are you sure you want to delete ${deleteTarget?.sku} (${deleteTarget?.name})? This removes all inventory records for this SKU.`}
        confirmLabel="Delete Product"
        onConfirm={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
        onCancel={() => setDeleteTarget(null)}
        loading={deleteMut.isPending}
      />
    </AppShell>
  );
}

export default function InventoryPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading inventory..." />}>
      <InventoryPageContent />
    </Suspense>
  );
}
