# Deployment

> The Docker and CI files below were written for this project but have not been run, because Docker wasn't installed on the machine it was built on. The app has been run and tested locally (SQLite, uvicorn and the Vite dev server) and deployed to Vercel. Treat the first container build as a test.

## Vercel (the live demo)

The repository deploys to Vercel as is: `vercel.json` builds the front end into static files and serves the API as one Python function (`api/index.py`).

How it differs from a normal server:

- **Start from a snapshot.** Serverless instances can only write to `/tmp`, which starts empty. `backend/seed/` holds a pre-built database and model (made with `python scripts/build_snapshot.py` from `backend`). A cold instance copies them into `/tmp` and is ready in about a second.
- **The simulation moves on requests.** There is no background loop on a serverless host, so `SENTINEL_SIM_MODE=on_demand` advances the world when requests arrive, by the wall time since the last tick (capped at 30 ticks). An open live stream ticks it every 2 seconds, so the dashboard keeps moving while someone is watching.
- **Stream tickets are signed tokens**, so any instance can check them.

To deploy from a clone:

```powershell
npx vercel link
npx vercel env add SENTINEL_JWT_SECRET production
npx vercel deploy --prod
```

Use a long random value for the secret. Set `SENTINEL_APP_ENV=production` too if you want the strict start-up check.

What to expect: the demo resets. Each instance starts from the same snapshot, and changes (assigned cases, applied reroutes, new users) last only as long as that instance does, usually minutes to hours. Two instances running at once can show slightly different worlds. For a lasting deployment, point `SENTINEL_DATABASE_URL` at a hosted PostgreSQL database and move the simulation to a scheduled job or a separate worker.

After changing the data model or the simulator, rebuild the snapshot before deploying:

```powershell
cd backend
.\.venv\Scripts\python scripts\build_snapshot.py
```

## Containers

| Image | Built from | What it runs |
|---|---|---|
| API | `backend/Dockerfile` | Python 3.13 slim, non-root user, `uvicorn app.main:app` on port 8100 with one worker. Health check on `/api/health` with a 2-minute start period for the first-boot training |
| Web | `frontend/Dockerfile` | Multi-stage: Node builds the static app, then nginx serves it on port 8080 and proxies `/api` to the API |

`frontend/nginx.conf` proxies `/api/` to `http://api:8100`, turns off buffering and sets a long read timeout on `/api/stream` so Server-Sent Events arrive immediately, and serves `index.html` for client-side routes.

## Docker Compose

`docker-compose.yml` runs PostgreSQL 16, the API and the web app.

```powershell
cd sentinel
docker compose up --build
```

Then open http://localhost:8080. The API container waits for PostgreSQL to be healthy, runs the migrations and bootstraps on first start (about a minute), and the web container waits for the API's health check.

Settings come from your shell or a `.env` file next to `docker-compose.yml`:

| Variable | Used for |
|---|---|
| `POSTGRES_PASSWORD` | Database password (defaults to a development value) |
| `SENTINEL_JWT_SECRET` | Token signing key (defaults to a development value) |
| `SENTINEL_APP_ENV` | Set to `production` to make the API refuse the development secret |

Trained models are kept in the `models` volume and the database in `pgdata`, so both survive restarts. `docker compose down -v` removes them.

## Production checklist

- Set `SENTINEL_APP_ENV=production` and a long random `SENTINEL_JWT_SECRET` (the API won't start otherwise).
- Set your own admin email and password through `SENTINEL_BOOTSTRAP_ADMIN_*`, and `SENTINEL_SEED_DEMO_USERS=false`.
- Use PostgreSQL, not SQLite.
- Serve over HTTPS (put TLS on nginx or a load balancer in front of it).
- Set `VITE_MAP_TILE_URL` at build time to a tile provider you have terms with. OpenStreetMap's public tile servers aren't meant for production traffic.
- Run exactly **one** API instance. The simulation engine and the event bus live inside the process, so a second instance would run a second simulation and its stream clients would miss the first one's events. Scaling out needs the engine moved to its own worker and the bus moved to Redis or PostgreSQL `LISTEN/NOTIFY` (see [limitations.md](limitations.md)).
- Collect logs from stdout (they're JSON, one object per line, with request IDs) and scrape `/api/metrics` with Prometheus. Keep `/api/metrics` off the public internet.
- Back up the database. The audit log is in it.

## CI

`.github/workflows/ci.yml` has four jobs:

1. **backend**: install, `ruff check`, `pytest --cov`.
2. **frontend**: `npm ci`, type check, unit tests, build.
3. **e2e** (after both): start the API with a smaller history, wait for health, install Playwright Chromium, run the end-to-end tests.
4. **docker** (after both): `docker compose build`.

The workflow paths assume `sentinel/` is the root of its own repository. Right now it sits inside a larger repository, where GitHub won't pick up `sentinel/.github/`. Move the folder to its own repository, or move the workflow to the outer repository's `.github/workflows/` and prefix the paths with `sentinel/`.

## Running without Docker

On a single server: install Python and Node, build the front end (`npm ci && npm run build`), serve `frontend/dist` with nginx using `frontend/nginx.conf` (change the upstream to `127.0.0.1:8100`), and run the API with a process manager such as systemd:

```
uvicorn app.main:app --host 127.0.0.1 --port 8100 --proxy-headers
```

Keep it at one worker for the reason above.
