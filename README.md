# SupplyMind AI

> **Predict. Understand. Optimize.**
> Enterprise AI-Powered Supply Chain Intelligence, Weather-Aware Risk Analytics & Decision Support Platform

---

## Executive Overview

**SupplyMind AI** is a unified, production-grade supply chain intelligence platform that brings together multi-warehouse inventory control, supplier SLA governance, shipment corridor visibility, live external weather intelligence, machine-learning forecasting, and a retrieval-augmented conversational copilot into one centralized decision-support system.

Modern supply chains fail in the gaps between disconnected tools—where inventory systems do not see weather forecasts, freight trackers do not trigger reorder intelligence, and BI dashboards only report disruptions after revenue has already been lost. SupplyMind AI closes those gaps by treating inventory, suppliers, shipments, weather, ML predictions, and enterprise SOP documents as **one interconnected intelligence graph**.

---

## Core Problems We Solve

1. **Reactive Stockouts & Capital Tie-Up**: Traditional systems rely on static reorder thresholds that fail during demand surges or supplier slowdowns. SupplyMind AI combines XGBoost + SARIMA demand forecasting with XGBoost stockout classification to surface days-of-cover risk and optimal reorder quantities before shortages hit.
2. **Weather-Blind Freight Delays**: Severe rainfall, high winds, and extreme temperatures routinely disrupt transit corridors without early warning. SupplyMind AI integrates live meteorological observations and 7-day forecasts directly into shipment risk scoring and ETA variance predictions—without requiring physical IoT hardware.
3. **Hidden Supplier Fragility**: Static vendor scorecards miss compounding SLA degradation. SupplyMind AI applies Random Forest risk classification across on-time rates, fulfillment consistency, lead times, and quality metrics to highlight single-source exposure early.
4. **Silent Operational Anomalies**: Unusual demand spikes, abnormal transit durations, and sudden vendor slippage often go unnoticed in spreadsheets. Unsupervised Isolation Forest detection flags outliers with explainable expected ranges and resolution workflows.
5. **Slow Decision Cycles**: Managers spend hours cross-referencing ERP exports, carrier portals, and internal SOP PDFs. **SupplyMind Copilot** combines role-scoped live database queries, ML outputs, and hybrid RAG document retrieval (`pgvector` + BM25) to answer complex operational questions in seconds—while a What-If Simulator lets teams stress-test disruptions before committing capital.

---

## How SupplyMind AI Compares to Alternatives

| Capability | Traditional ERP / WMS | Generic BI Dashboards | Standalone Freight Trackers | **SupplyMind AI** |
|---|---|---|---|---|
| **Multi-Warehouse Inventory & PO Ledger** | Yes | Read-only | No | **Yes (Full CRUD + Movement Audit)** |
| **ML Demand Forecasting (XGBoost & SARIMA)** | Basic moving averages | Historical charts only | No | **Yes (Chronological splits, MAE/RMSE/MAPE, CI bands)** |
| **Stockout Risk & Explainable Reorder Timing** | Static min/max rules | Manual | No | **Yes (XGBoost Classifier + Feature Importance)** |
| **Weather-Aware Shipment Risk & ETA** | No | No | Carrier status only | **Yes (Open-Meteo Forecasts + XGBoost ETA)** |
| **Supplier Risk Modeling (Random Forest)** | Static scorecards | Retrospective | No | **Yes (Predicted Risk vs Historical SLA)** |
| **Unsupervised Anomaly Detection** | No | Threshold alerts only | No | **Yes (Isolation Forest + Investigation Workflow)** |
| **AI Copilot (Live DB + Hybrid RAG SOPs)** | No | Basic text-to-SQL | No | **Yes (RBAC-Scoped DB Tools + `pgvector` & BM25)** |
| **What-If Disruption Simulator** | Costly add-on | No | No | **Yes (Demand, Lead-Time, Weather & Outage Scenarios)** |
| **Human-in-the-Loop Decision Engine** | Rigid workflows | Passive alerts | Passive alerts | **Yes (Cross-Domain Alerts Requiring Approval)** |

---

## Business Benefits

- **Reduced Stockout & Expediting Costs**: Proactive reorder signals and lead-time-adjusted cover estimates prevent emergency air freight and lost sales.
- **Higher On-Time Delivery Reliability**: Early detection of weather-impacted corridors and carrier ETA variance enables receiving teams and planners to reroute or buffer inventory ahead of delays.
- **Resilient Supplier Sourcing**: Quantified supplier risk scores paired with what-if outage simulations support dual-sourcing and safety-stock decisions.
- **Audit-Ready Governance & Human Control**: Every critical recommendation requires human approval, every mutation is captured in immutable audit logs, and uploaded SOP documents undergo prompt-injection sanitization.
- **Zero-Hardware Scalability**: Built on external meteorological APIs and stored route telemetry—deployable across global hubs without sensor procurement or field maintenance.

---

## Platform Capabilities

- **Executive Intelligence Dashboard**: Real-time KPIs, date-windowed analytics, demand trends, inventory valuation distribution, shipment status, supplier scorecards, and cross-domain decision alerts.
- **Inventory & Procurement Management**: Multi-warehouse stock tracking, category governance, purchase orders, stock status classification (`In Stock`, `Low Stock`, `Out of Stock`, `Overstocked`), and SKU movement ledgers.
- **Shipments & Corridor Mapping**: Full shipment lifecycle management, event timelines, interactive corridor maps, and ML-predicted vs expected delivery tracking.
- **Weather Intelligence Engine**: Provider-abstracted Open-Meteo current conditions, hourly/daily forecasts, location geocoding, hub weather monitoring, and shipment corridor risk scoring with intelligent caching and stale-data transparency.
- **Machine Learning Suite**: Independent, versioned training and inference pipelines (`XGBoost`, `SARIMA`, `Random Forest`, `Isolation Forest`) with persisted model artifacts, evaluation metrics, and explicit baseline fallbacks when models are untrained.
- **SupplyMind Copilot**: Provider-independent LLM orchestration (local or hosted APIs) grounded in live read-only operational queries and hybrid semantic (`pgvector`) + keyword (`BM25`) document retrieval over uploaded PDF, DOCX, and TXT SOPs.
- **What-If Scenario Simulator**: Instant impact estimation for demand surges, supplier delays, severe weather events, inventory drops, and high-risk supplier outages.
- **Enterprise Reporting**: Filtered operational, financial, weather, risk, and anomaly reports with instant CSV and formatted PDF export.

---

## Technology & Security Posture

- **Frontend**: Next.js (App Router), React, TypeScript, Tailwind CSS, Recharts, TanStack Query, Zustand, React Hook Form + Zod, Leaflet.
- **Backend**: Modular monolithic FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL + `pgvector`, WebSocket alert streaming.
- **Security & Access Control**: Argon2 password hashing, stateless JWT authentication, 5-tier Role-Based Access Control (`Admin`, `Supply Chain Manager`, `Inventory Manager`, `Logistics Manager`, `Viewer`), sliding-window rate limiting, strict Pydantic request validation, SQL-injection-safe ORM queries, upload validation, prompt-injection filtering, and secret-redacted structured logging.
- **Infrastructure Readiness**: Containerized services with PostgreSQL backup & recovery procedures documented in [docs/DATABASE_BACKUP.md](./docs/DATABASE_BACKUP.md).
