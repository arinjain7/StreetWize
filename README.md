# Streve Portal – Deployment Guide (FastAPI + Static Frontend)

This repo contains a FastAPI backend that serves the REST API under `/api` and serves the static frontend from `/frontend` via `StaticFiles`. A minimal ML model (scikit‑learn) and an optional Transformers sentiment pipeline are included.

## 1) Prerequisites

- Python 3.9+ (3.11 recommended)
- Git
- Optional: Docker + Docker Compose (for containerized deploys)

## 2) Local development (no Docker)

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt

# (Optional) rebuild the small demo risk model to match your local sklearn version
python backend/train_ml.py

# Run API + static site on http://127.0.0.1:8000
export ALLOWED_ORIGINs="*"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000/` for the UI. The frontend uses `frontend/config.js` to choose the API base:
- If served by the backend (port 8000/8001 or non‑localhost domain), it calls relative `/api`.
- If you serve the HTML separately (e.g., VSCode Live Server on port 5500), it points to `http://127.0.0.1:8000/api`.

## 3) Docker local run

```bash
docker build -t streve-portal .
docker run --rm -p 8000:8000 -e ALLOWED_ORIGINS="*" streve-portal
# or via compose:
docker compose up --build
```

Open `http://127.0.0.1:8000/`.

## 4) Production deploy (Render / Railway / any Docker host)

### Option A: Render (Docker)
1. Commit & push this repo to GitHub.
2. In Render, “New +” → “Web Service” → “Build from a Dockerfile”.
3. Environment:
   - `PORT=8000`
   - `ALLOWED_ORIGINS=https://your-domain.com` (comma‑separated if multiple).
4. Deploy. Render will build the Dockerfile and serve the app at your URL.

### Option B: Any VPS with Docker
1. Copy the repo to the server.
2. Install Docker + Docker Compose.
3. `docker compose up -d --build`
4. Put a reverse proxy (Caddy/Nginx/Traefik) in front to terminate TLS and proxy to `localhost:8000`.

## 5) Environment variables

| VAR              | Purpose                                 | Default |
|------------------|------------------------------------------|---------|
| `PORT`           | Uvicorn port inside container            | `8000`  |
| `ALLOWED_ORIGINS`| CSV of allowed CORS origins              | `*`     |

> For production, set `ALLOWED_ORIGINS` to your site origin(s), e.g. `https://app.example.com,https://www.example.com`

## 6) Health check

- `GET /api/vendors` (returns JSON list)
- You can also add a `/healthz` route if your platform needs a simple 200 OK.

## 7) Notes on ML/DL

- We ship a tiny `backend/train_ml.py` to generate `backend/rice_model.pkl` (demo).
- The app can optionally use `transformers` for sentiment if installed. On small containers you can omit `torch`/`transformers` to reduce size.

## 8) Security & Production Hardening (Recommended)

- Replace static OTP with a real provider (Twilio/MSG91) and store secrets in env.
- Restrict `ALLOWED_ORIGINS` to your actual domains.
- Swap JSON file store for a DB (e.g., Postgres) with unique constraints on `pan`, `aadhar`, `fssai`, and `(name,type,location)`.
- Run behind a reverse proxy (TLS, gzip, caching).
- Add `/healthz` and basic structured logging.

## 9) Troubleshooting

- If the frontend can’t reach the API on cloud, ensure:
  - The service is listening on `0.0.0.0:PORT` (Dockerfile already does).
  - `config.js` uses the correct base. If the UI is served by the backend, relative `/api` works; if UI is hosted elsewhere, set `window.API_BASE` accordingly.
- If you see scikit‑learn “InconsistentVersionWarning” rebuild the model:
  ```bash
  python backend/train_ml.py
  ```
- If you get a CORS error in browser, set `ALLOWED_ORIGINS` to your domain(s).

---

That’s it. If you tell me your exact target (Render, Railway, EC2, etc.), I’ll provide copy‑paste commands and any required infra config (Nginx/Caddy config, GitHub Actions, etc.).

