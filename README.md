# SupplyMind AI
> **Predict. Understand. Optimize.**
> AI-Powered Supply Chain Intelligence & Decision Support Platform

SupplyMind AI integrates multi-warehouse inventory management, supplier SLA analytics, shipment tracking with stored corridor mapping, live Open-Meteo weather intelligence, scikit-learn / XGBoost / SARIMA machine-learning pipelines, a hybrid RAG + database-connected AI Assistant (**SupplyMind Copilot**), a weather-aware decision engine, a what-if scenario simulator, and CSV/PDF reporting in one cohesive platform.

---

## Architecture Overview
- **Frontend**: Next.js (App Router), React, TypeScript, Tailwind CSS, Recharts, TanStack Query, Zustand, React Hook Form + Zod, Leaflet maps.
- **Backend**: Modular monolithic FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16 + `pgvector`, Argon2 password hashing, JWT RBAC (`Admin`, `Supply Chain Manager`, `Inventory Manager`, `Logistics Manager`, `Viewer`).
- **Machine Learning (`backend/app/ml/`)**:
  - **Demand Forecasting**: XGBoost Regression & SARIMA (`statsmodels`), chronological split, MAE/RMSE/MAPE evaluation.
  - **Stockout Prediction**: XGBoost Classifier with feature importance explainability.
  - **ETA Prediction**: XGBoost Regression incorporating route distance, timing, and weather features.
  - **Supplier Risk**: Random Forest Classifier comparing predicted risk vs historical SLA.
  - **Anomaly Detection**: Isolation Forest across demand spikes, transit duration, and supplier performance.
- **Weather Intelligence**: Open-Meteo REST API + Geocoding API with backend caching, TTL refresh, and stale-data indicators (no fabricated live weather; no physical IoT hardware).
- **SupplyMind Copilot**: Provider-independent LLM adapter (Ollama or OpenAI-compatible API + grounded deterministic fallback), PDF/DOCX/TXT ingestion, prompt-injection filtering, `pgvector` + Okapi BM25 hybrid retrieval, and controlled read-only DB tool queries.

---

## Quick Start (Docker Compose)

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL (`pgvector`), FastAPI backend, and Next.js frontend:
   ```bash
   docker compose up --build
   ```
3. Access:
   - Frontend UI: http://localhost:3000
   - Backend API Docs (Swagger): http://localhost:8000/docs

---

## Local Development Setup

### Backend (FastAPI)
```bash
cd backend
pip install -r requirements.txt
# Run Alembic migrations (against PostgreSQL)
alembic upgrade head
# Start API server (auto-seeds demonstration dataset if empty)
uvicorn app.main:app --reload --port 8000
```

### Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```

---

## Demonstration Accounts (Seeded Automatically)
| Role | Email | Password | Access Scope |
|---|---|---|---|
| Admin | `admin@supplymind.ai` | `Admin1234!` | Full access + user/demo management |
| Supply Chain Manager | `manager@supplymind.ai` | `Manager1234!` | All operational & analytical modules |
| Inventory Manager | `inventory@supplymind.ai` | `Inventory1234!` | Inventory, demand, stockout |
| Logistics Manager | `logistics@supplymind.ai` | `Logistics1234!` | Shipments, ETA, weather intelligence |
| Viewer | `viewer@supplymind.ai` | `Viewer1234!` | Read-only access |

---

## Running Tests

### Backend (Pytest)
```bash
cd backend
python -m pytest -v
```

### Frontend (Vitest + TypeScript + Production Build)
```bash
cd frontend
npm test
npx tsc --noEmit
npm run build
```

---

## Documentation
- [DEVELOPMENT_STATUS.md](./DEVELOPMENT_STATUS.md) — Phase completion tracking
- [docs/DATABASE_BACKUP.md](./docs/DATABASE_BACKUP.md) — PostgreSQL & pgvector backup/restore guide
