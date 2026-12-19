# SwapCircle – Smart, Location-Based, Money-Free Item Exchange Platform

SwapCircle enables permanent, money-free physical item exchanges across **2-person**, **mandatory 3-person circular**, and **extended 4+ person cycles**, backed by geotagged image verification, atomic reservations, real-time chat, and reputation/dispute governance.

## Integrated Team Architecture (All 4 Members)
- **Member 1 (`frontend/`)** – React 19 + TypeScript + Tailwind CSS v4 + Vite 6 web interface (`Home`, `My items`, `Circles`, `Exchange`, `Impact`) matching [SwapCircle Three-Way Exchange.pdf](SwapCircle%20Three-Way%20Exchange.pdf).
- **Member 2 (`backend/`)** – FastAPI core, Supabase JWT auth & RBAC, SQLAlchemy models & Alembic migrations, EXIF geotag verification (`ExifRead` + `Pillow`), atomic reservations, permanent ownership transfer, and Admin/Audit APIs.
- **Member 3 (`matching-engine/` & `backend/app/routers/{locations,matching}.py`)** – Pure-Python NetworkX item-level graph builder, bounded 2/3/4+ cycle detector, explainable compatibility scorer, PostGIS spatial discovery queries, pre-reservation revalidation, and wishlist alerts.
- **Member 4 (`backend/app/routers/{exchanges,chat,notifications,reviews,disputes}.py`)** – 10-state exchange lifecycle state machine, WebSocket `ConnectionManager` for private/group chat & notifications, review/dispute/appeal contracts, and impact metrics.

## Quick Start

### 1. Backend API & Tests
```powershell
pip install -r requirements.txt
python -m pytest matching-engine/tests -v
cd backend
python -m pytest -v
python scripts/seed_dev.py
uvicorn app.main:app --reload --port 8000
```
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Web App
```powershell
cd frontend
npm.cmd install
npm.cmd run build
npm.cmd run dev -- --port 5173
```
Open `http://localhost:5173`
