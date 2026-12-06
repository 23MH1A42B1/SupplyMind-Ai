import React from "react";
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Badge, Button, statusTone } from "@/components/ui/primitives";
import { loginSchema, productSchema, registerSchema, supplierSchema } from "@/lib/schemas";

describe("SupplyMind AI Form Validation Schemas", () => {
  it("validates login credentials", () => {
    expect(loginSchema.safeParse({ email: "admin@supplymind.ai", password: "secret" }).success).toBe(true);
    expect(loginSchema.safeParse({ email: "bad-email", password: "" }).success).toBe(false);
  });

  it("enforces password length on registration", () => {
    expect(
      registerSchema.safeParse({
        full_name: "Test User",
        email: "test@supplymind.ai",
        password: "short",
        role_name: "Viewer",
      }).success
    ).toBe(false);
    expect(
      registerSchema.safeParse({
        full_name: "Test User",
        email: "test@supplymind.ai",
        password: "ValidPassword123!",
        role_name: "Supply Chain Manager",
      }).success
    ).toBe(true);
  });

  it("validates product and supplier schemas", () => {
    expect(
      productSchema.safeParse({
        sku: "SM-100",
        name: "PLC Controller",
        category_id: 1,
        supplier_id: 1,
        warehouse_id: 1,
        unit_price: 120,
        current_stock: 50,
        minimum_stock: 10,
        reorder_quantity: 40,
        maximum_stock: 400,
        lead_time_days: 5,
      }).success
    ).toBe(true);

    expect(
      supplierSchema.safeParse({
        supplier_code: "SUP-99",
        name: "Apex Supply",
        city: "Munich",
        country: "Germany",
        avg_delivery_time_days: 5,
        on_time_delivery_rate: 95,
        order_fulfillment_rate: 97,
        quality_score: 91,
        historical_delays: 1,
      }).success
    ).toBe(true);
  });
});

describe("SupplyMind UI Primitives", () => {
  it("renders Badge and Button with expected status tones", () => {
    expect(statusTone("Critical")).toBe("danger");
    expect(statusTone("In Stock")).toBe("success");
    expect(statusTone("In Transit")).toBe("blue");

    render(
      <div>
        <Badge tone={statusTone("Low Stock")}>Low Stock</Badge>
        <Button>Save Changes</Button>
      </div>
    );
    expect(screen.getByText("Low Stock")).toBeTruthy();
    expect(screen.getByText("Save Changes")).toBeTruthy();
  });
});
