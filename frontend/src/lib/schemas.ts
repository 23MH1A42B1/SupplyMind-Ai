import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

export const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters"),
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  role_name: z.enum([
    "Supply Chain Manager",
    "Inventory Manager",
    "Logistics Manager",
    "Viewer",
  ]),
  department: z.string().optional(),
});

export const productSchema = z.object({
  sku: z.string().min(2, "SKU is required"),
  name: z.string().min(2, "Product name is required"),
  description: z.string().optional(),
  category_id: z.coerce.number().int().positive("Select a category"),
  supplier_id: z.coerce.number().int().positive("Select a supplier"),
  warehouse_id: z.coerce.number().int().positive("Select a warehouse"),
  unit_price: z.coerce.number().positive("Unit price must be greater than 0"),
  current_stock: z.coerce.number().int().min(0, "Stock cannot be negative"),
  minimum_stock: z.coerce.number().int().min(0),
  reorder_quantity: z.coerce.number().int().positive("Reorder quantity must be positive"),
  maximum_stock: z.coerce.number().int().positive("Max stock must be positive"),
  lead_time_days: z.coerce.number().int().min(1),
});

export const supplierSchema = z.object({
  supplier_code: z.string().min(2, "Supplier code is required"),
  name: z.string().min(2, "Supplier name is required"),
  contact_person: z.string().optional(),
  email: z.string().email("Invalid email").or(z.literal("")).optional(),
  phone: z.string().optional(),
  city: z.string().min(2, "City is required"),
  country: z.string().min(2, "Country is required"),
  avg_delivery_time_days: z.coerce.number().positive(),
  on_time_delivery_rate: z.coerce.number().min(0).max(100),
  order_fulfillment_rate: z.coerce.number().min(0).max(100),
  quality_score: z.coerce.number().min(0).max(100),
  historical_delays: z.coerce.number().int().min(0),
});

export const shipmentSchema = z.object({
  shipment_code: z.string().min(3, "Shipment code is required"),
  origin_city: z.string().min(2),
  origin_country: z.string().min(2),
  origin_lat: z.coerce.number().min(-90).max(90),
  origin_lon: z.coerce.number().min(-180).max(180),
  destination_city: z.string().min(2),
  destination_country: z.string().min(2),
  destination_lat: z.coerce.number().min(-90).max(90),
  destination_lon: z.coerce.number().min(-180).max(180),
  carrier: z.string().min(2),
  status: z.enum(["Pending", "Processing", "In Transit", "Delayed", "Delivered", "Cancelled"]),
  expected_delivery: z.string().min(1, "Expected delivery date is required"),
  quantity: z.coerce.number().int().positive(),
});
