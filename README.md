# TravelMind AI — Intelligent Travel Management Platform

TravelMind AI is a full-stack GenAI travel planning, real-places itinerary generation, interactive mapping, group expense management, and booking-assistance platform built with **React + TypeScript + Tailwind CSS**, **FastAPI + LangGraph + MCP**, and **PostgreSQL 16 + SQLAlchemy 2 + Alembic**.

## Live Deployment

- **Live Application (HTTPS):** [https://dive-easier-critics-burst.trycloudflare.com](https://dive-easier-critics-burst.trycloudflare.com)
- **Health & Database Readiness:** [`/health`](https://dive-easier-critics-burst.trycloudflare.com/health) · [`/ready`](https://dive-easier-critics-burst.trycloudflare.com/ready)
- **GitHub Repository:** [https://github.com/Ayush1016/TravelMindAI](https://github.com/Ayush1016/TravelMindAI)

> *Note:* Hosted on AWS EC2 (`ap-south-1`, ARM64 `t4g.small`) with single-origin loopback Nginx + Cloudflare Quick Tunnel (`trycloudflare.com`). If the EC2 tunnel service restarts, the ephemeral `*.trycloudflare.com` hostname rotates automatically via [`scripts/sync_tunnel_origin.sh`](./scripts/sync_tunnel_origin.sh).

---

## Key Capabilities

- **Grounded AI Itinerary Generation & Copilot:** Single LangGraph workflow + Pydantic-validated structured outputs using real, verifiable venues from OpenStreetMap (Nominatim/Overpass) and optional Google Places — preventing fabricated venue names, coordinates, or prices.
- **Conversational AI Travel Copilot & Dynamic Replanning:** Natural-language itinerary refinement and one-click replanning for rain forecasts, transit delays, budget cuts, or single-day regeneration.
- **Interactive Maps, Routing & Street View:** Numbered visit-order markers, OSRM road routing (distance + duration), nearby essentials (restaurants, hospitals, pharmacies, ATMs), and interactive Google Street View / external panorama fallback.
- **Transport & Real Hotel Discovery:** Airport/route validation, Duffel Sandbox flight offers, road/rail alternatives for non-flight routes, and verified hotel discovery with honest availability labelling.
- **Human-in-the-Loop Booking & PDF Extraction:** Explicit user approval before sandbox reservations, downloadable PDF itineraries, and ticket/hotel confirmation PDF metadata extraction.
- **Group Travel & Budget Management:** Planned vs. confirmed vs. actual expense tracking, split-settlement calculations, weather-aware packing checklists, and expiring token-based email invitations.

---

## Production Architecture (`ap-south-1`)

```mermaid
flowchart LR
    Browser["Browser (HTTPS)"] --> Edge["Cloudflare Quick Tunnel / CloudFront"]
    Edge --> Nginx["Loopback Nginx (127.0.0.1:8080)"]
    Nginx -->|"Static SPA (/*)"| Dist["Frontend Bundle (Synced from Private S3)"]
    Nginx -->|"/api/* + X-Origin-Verify"| API["FastAPI + LangGraph + MCP (127.0.0.1:8000)"]
    API --> PG["PostgreSQL 16 (Internal Docker Network)"]
    PG -->|"Daily systemd pg_dump"| S3Bak["Private Encrypted S3 Backups"]
```

- **Zero Inbound Ports Needed (Quick Tunnel Mode):** EC2 Security Group operates with `0` inbound rules; SSH (`22`), PostgreSQL (`5432`), and FastAPI (`8000`) have zero public exposure, and host administration runs exclusively through **AWS Systems Manager (SSM)**.
- **Defense-in-Depth:** Strict JWT secret entropy validation, `X-Origin-Verify` shared-secret middleware (`hmac.compare_digest`), Nginx `/api/auth/` rate limiting, non-root Docker execution, and IMDSv2 enforcement.

---

## Tech Stack & External Provider Modes

| Layer / Integration | Technology / Provider | Missing-Credential Fallback |
| :--- | :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS 4, Leaflet | OpenStreetMap tiles & external Street View links when `VITE_GOOGLE_MAPS_API_KEY` is unset |
| **Backend & AI** | Python 3.11+, FastAPI, LangChain, LangGraph, MCP | Deterministic grounded Demo Mode when `OPENROUTER_API_KEY` is unset |
| **Database** | PostgreSQL 16, SQLAlchemy 2.x (`psycopg` v3), Alembic | Local SQLite supported for standalone local development only |
| **Places & Routing** | OpenStreetMap Nominatim, Overpass API, OSRM, Google Maps | Free OSM/Overpass/OSRM providers work out of the box without paid keys |
| **Weather** | Open-Meteo Forecast API | Live 16-day forecast out of the box (no API key required) |
| **Flights** | Duffel Sandbox API (`duffel_test_*`) | Route-validated ground/rail guidance & clearly labelled estimates |

---

## Repository Structure

```text
TravelMind/
│
├── backend/                 # FastAPI app, LangGraph agent, MCP server, Alembic migrations & pytest suite
├── frontend/                # React + TypeScript SPA, Tailwind CSS, Leaflet/Google Maps & Playwright E2E
│
├── nginx/                   # Single-origin dev & hardened production Nginx reverse-proxy configs
├── infra/                   # CloudFront Function & EC2 systemd units (backup timer, Cloudflare Tunnel)
│
├── scripts/                 # Operational scripts (PostgreSQL S3 backup, Quick Tunnel origin auto-sync)
├── docs/                    # Minimal AWS production deployment & operations guide
├── tests/                   # Cross-stack test runner & test suite documentation
│
├── docker-compose.dev.yml   # Local full-stack development Compose (PostgreSQL 16 + Backend + Frontend)
├── docker-compose.prod.yml  # Production EC2 Compose (PostgreSQL 16 + ECR Backend + Loopback Nginx)
├── .dockerignore
├── .gitignore
├── .env.example
├── README.md
└── LICENSE
```

---

## 1. Local Development Startup

### Environment Configuration (`.env`)
Copy `.env.example` to `.env`, configure a strong `JWT_SECRET_KEY` (≥ 32 random characters), and optionally add external provider keys:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

### Backend (FastAPI + LangGraph + Alembic)
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### Frontend (React + TypeScript + Vite)
```powershell
cd frontend
npm ci
npm run dev
```
Open `http://localhost:5173`.

---

## 2. Docker Compose & AWS Deployment

### Local Full-Stack Stack (`docker-compose.dev.yml`)
```powershell
docker compose -f docker-compose.dev.yml up --build -d
```
- **Frontend:** `http://localhost:5173`
- **Backend API & OpenAPI Docs:** `http://localhost:8000/docs` (disabled automatically when `ENVIRONMENT=production`)
- **PostgreSQL 16:** `127.0.0.1:5432` (persistent volume `postgres_data`)

### Production Minimal AWS Deployment (`docker-compose.prod.yml`)
See [docs/DEPLOY_AWS_MINIMAL.md](./docs/DEPLOY_AWS_MINIMAL.md) for the complete `ap-south-1` deployment guide (Private S3, Amazon ECR, EC2 `t4g.small` ARM64, internal PostgreSQL 16, single-origin loopback Nginx + Cloudflare Quick Tunnel or CloudFront OAC, GitHub Actions OIDC CI/CD, and automated `AES256`-encrypted S3 backups).

### Optional SQLite-to-PostgreSQL Data Migration
```powershell
cd backend
$env:TARGET_DATABASE_URL = "postgresql+psycopg://<USER>:<PASSWORD>@127.0.0.1:5432/travelmind"
.\.venv\Scripts\python.exe -m scripts.migrate_sqlite_to_postgres
```

---

## 3. Testing & Verification

```powershell
# Cross-stack verification runner (offline pytest + TypeScript check + Compose validation)
.\tests\run_all_tests.ps1

# Backend offline unit, integration, security & DB reliability tests
cd backend
.\.venv\Scripts\pytest.exe -p no:langsmith -v -m "not live"

# Backend live external API integration tests (Open-Meteo, Nominatim, OSRM, Overpass, Duffel)
.\.venv\Scripts\pytest.exe -p no:langsmith -v -m "live"

# Frontend Playwright E2E browser journeys
cd frontend
npx playwright test
```

---

## 4. License & Third-Party Notices

First-party source code in this repository is licensed under the [MIT License](./LICENSE).

**Third-Party Dependency Notice:** The backend document-extraction and PDF-export services ([`backend/app/services/pdf_extractor.py`](./backend/app/services/pdf_extractor.py) and [`backend/app/services/pdf_itinerary.py`](./backend/app/services/pdf_itinerary.py)) depend on [`PyMuPDF` (`pymupdf`)](https://github.com/pymupdf/PyMuPDF), which is dual-licensed by Artifex under **GNU AGPL-3.0** or a commercial license. Open-source deployments where complete source code remains publicly available satisfy AGPL-3.0 source availability; closed-source commercial SaaS deployments should either obtain an Artifex commercial license or replace `pymupdf` with permissively licensed PDF libraries (such as `pypdf` / `reportlab`).
