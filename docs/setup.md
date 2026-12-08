# Setup

## Requirements

- Python 3.12 or newer (built and tested on 3.13)
- Node.js 20 or newer (tested on 20.18)
- For end-to-end tests: Microsoft Edge or Google Chrome, or Playwright's bundled Chromium
- Optional: Docker with Compose v2 for the containerized stack

## Back end

```powershell
cd sentinel\backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env      # optional, every setting has a default
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

macOS and Linux:

```bash
cd sentinel/backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

The first start runs the migrations, seeds the hubs, lanes and users, generates 6,000 historical shipments, trains model v1 and starts the simulation. Expect about a minute. You'll see JSON log lines for each stage, ending with the engine starting.

Use `requirements.txt` instead of `requirements-dev.txt` if you don't need the test tools.

## Front end

```powershell
cd sentinel\frontend
npm install
npm run dev
```

The app runs on http://localhost:5180 and proxies `/api` to http://127.0.0.1:8100. To point it at another API during development, change the proxy target in `vite.config.ts`.

For a production build: `npm run build` writes static files to `dist/`. Serve them with any web server that also proxies `/api` to the back end (see `frontend/nginx.conf`).

## Signing in

The seeded accounts are described in the [README](../README.md#demo-accounts). The admin email and password come from `SENTINEL_BOOTSTRAP_ADMIN_EMAIL` and `SENTINEL_BOOTSTRAP_ADMIN_PASSWORD`; set your own in `.env` before the first start if you don't want the defaults. These values are only read when the users table is empty.

## Environment variables

All back-end settings use the `SENTINEL_` prefix and can go in `backend/.env` or the real environment.

| Variable | Default | What it does |
|---|---|---|
| `SENTINEL_APP_ENV` | `development` | `production` turns on strict checks (refuses the default JWT secret) |
| `SENTINEL_LOG_LEVEL` | `INFO` | |
| `SENTINEL_DATABASE_URL` | `sqlite:///<backend>/sentinel.db` | For PostgreSQL: `postgresql+psycopg://user:pass@host:5432/sentinel` |
| `SENTINEL_MODEL_DIR` | `<backend>/model_store` | Where trained model bundles are written |
| `SENTINEL_JWT_SECRET` | development value | Set a long random string anywhere shared |
| `SENTINEL_JWT_EXPIRE_MINUTES` | `120` | |
| `SENTINEL_CORS_ORIGINS` | `["http://localhost:5180"]` | JSON list. Not needed when the UI and API share an origin |
| `SENTINEL_SIM_ENABLED` | `true` | Turn the simulation engine off (tests do) |
| `SENTINEL_SIM_MODE` | `loop` | `loop` ticks in the background; `on_demand` ticks when requests arrive (used on Vercel) |
| `SENTINEL_SEED_SNAPSHOT_DIR` | unset | Folder with a pre-built `sentinel.db` and `model_store/`, copied in if the database doesn't exist yet |
| `SENTINEL_SIM_TICK_SECONDS` | `2` | Real seconds between ticks |
| `SENTINEL_SIM_MINUTES_PER_TICK` | `20` | Simulated minutes per tick |
| `SENTINEL_SIM_TARGET_ACTIVE` | `160` | Live shipments the engine keeps in flight |
| `SENTINEL_SEED_HISTORY` | `6000` | Historical shipments generated on first boot |
| `SENTINEL_RISK_THRESHOLD` | `0.6` | Risk at which a case opens |
| `SENTINEL_BOOTSTRAP_ADMIN_EMAIL` | see `.env.example` | First admin account |
| `SENTINEL_BOOTSTRAP_ADMIN_PASSWORD` | see `.env.example` | First admin password |
| `SENTINEL_SEED_DEMO_USERS` | `true` | Also create the demo controller and analyst |

Front end (Vite, set at build time):

| Variable | Default | What it does |
|---|---|---|
| `VITE_MAP_TILE_URL` | OpenStreetMap standard tiles | Map tile URL template. OpenStreetMap's tile servers are fine for development but not for production traffic; use a tile provider you have an agreement with |

## Resetting the data

Stop the API, then delete the database and model store:

```powershell
cd sentinel\backend
Remove-Item sentinel.db*, model_store -Recurse
```

The next start rebuilds everything. The simulation is seeded, so the network and history come out the same each time; the live part varies with timing.

## Useful commands

| What | Command (from `backend`) |
|---|---|
| Run migrations by hand | `.\.venv\Scripts\alembic upgrade head` |
| New migration after a model change | `.\.venv\Scripts\alembic revision --autogenerate -m "describe it"` |
| Tests | `.\.venv\Scripts\python -m pytest` |
| Lint | `.\.venv\Scripts\ruff check app tests` |

| What | Command (from `frontend`) |
|---|---|
| Type check | `npm run typecheck` |
| Unit tests | `npm test` |
| End-to-end tests (needs the API running) | `npm run e2e` |
| Regenerate screenshots (needs both servers) | `node e2e/screenshots.mjs` |

## Troubleshooting

- **Port 5180 in use.** Vite is set to `strictPort`, so it stops instead of moving to another port. Free the port or change it in `vite.config.ts`.
- **Map is blank.** The tiles load from the internet. Check your connection or set `VITE_MAP_TILE_URL`.
- **"Live" indicator says reconnecting.** The API is down or restarting. The client retries with backoff and catches up when it's back.
- **Login says too many attempts.** The rate limit is 8 per minute per client. Wait a minute.
