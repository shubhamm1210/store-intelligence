# Store Intelligence — React Dashboard

The React frontend lives in `frontend/` and consumes the existing FastAPI analytics API.

## Frontend setup

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Vite runs at `http://localhost:5173` by default. The dashboard calls `http://localhost:8000` unless `VITE_API_URL` is set.

Create `frontend/.env` for a different API origin:

```env
VITE_API_URL=http://localhost:8000
```

Production defaults to the same origin under `/api`. Set `VITE_API_URL` to override it for a separate FastAPI host. The [combined Vercel package](../deploy/README.md) enables the sample player with `VITE_PUBLIC_SAMPLES=true` and serves the matching observations through FastAPI.

## API configuration

The FastAPI service reads comma-separated browser origins from `ALLOWED_ORIGINS`:

```env
ALLOWED_ORIGINS=http://localhost:5173,https://your-dashboard.vercel.app
```

Keep the API URL public, but never put database credentials or private secrets in a `VITE_*` variable.

## Optional frontend-only Vercel deployment

Create a Vercel project from this repository with:

- Root Directory: `frontend`
- Framework Preset: Vite
- Build Command: `npm run build`
- Output Directory: `dist`
- Environment Variable: `VITE_API_URL` = deployed FastAPI origin

The included `vercel.json` handles client-side route fallback.

## Existing backend and pipeline

The React dashboard replaces the Streamlit presentation layer only. It keeps the existing FastAPI endpoints and does not change the YOLOv8 + ByteTrack pipeline or SQLite event schema.

The backend still needs a host with durable storage mounted at the same path used by both the video pipeline and API. A frontend deployment alone does not make the analytics API or video-processing pipeline publicly available.
