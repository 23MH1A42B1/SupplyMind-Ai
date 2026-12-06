import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: "SupplyMind AI — Predict. Understand. Optimize.",
  description:
    "AI-Powered Supply Chain Intelligence, Weather-Aware Logistics, ML Forecasting, and Decision Support Platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#F8FAFC] text-[#111827]">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
