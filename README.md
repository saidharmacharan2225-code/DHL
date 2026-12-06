# Sentinel: shipment risk control tower

Sentinel watches every shipment in flight, predicts which ones will miss their promised delivery window, explains why, and gives the operations team a ranked set of fixes (reroute, mode upgrade, customs pre-clearance) with the cost, time and CO2e trade-off of each. Flagged shipments open exception cases automatically, so the team works one queue with response SLAs, owners, notes and an audit trail.

It was built as a portfolio project around a real problem in DHL's business (late shipments caused by disruptions, hub congestion and customs holds, found too late to act). **It is not a DHL product and holds no DHL data.** Every shipment, customer, carrier, price and disruption comes from a scenario simulator, and the UI labels it "Simulated data" everywhere it appears. Hub locations are real airports and ports; everything else is synthetic.

![Overview](docs/screenshots/02-overview.png)

## What it does

- **Live network view.** A simulation engine moves 160 shipments through a 30-hub multi-modal network (air, road, rail, ocean) in accelerated time and streams every event to the browser over Server-Sent Events.
- **Delay prediction.** A gradient boosting model, trained on 6,000 synthetic historical shipments, scores each active shipment for the chance of arriving late beyond its service grace window, plus an expected delay in hours. Each score comes with the factors that drove it.
- **Mitigation planner.** For a risky shipment, the planner searches alternative routes (Dijkstra and Yen's k-shortest paths) and customs pre-clearance, re-scores each option with the model, drops options that are worse than doing nothing, and ranks the rest by the weights the controller sets for time, cost and emissions. Applying an option replans the shipment for real.
- **Exception workflow.** Cases open on their own when risk crosses the threshold. Controllers assign, acknowledge, mitigate, resolve or dismiss them with a reason code, add notes, and track SLA. Cases close automatically when the shipment is delivered.
- **Disruptions.** Weather, strikes, congestion, customs outages and capacity shortfalls appear on their own, and controllers can inject their own to test the network.
- **Analytics.** On-time rate, deliveries, delay causes, lane performance, emissions by mode and service level. Every number is computed from the database on request.
- **Model management.** Metrics (ROC AUC, PR AUC, Brier score, precision and recall), a calibration chart, feature importance, retraining on the latest deliveries and version activation.
- **Users, roles and audit.** Admin, controller and analyst roles, user management, notifications and an audit log of every change.

## Quick start (Windows, macOS, Linux)

Needs Python 3.12+ (3.13 tested) and Node 20+.

Backend, from `sentinel/backend`:

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

On macOS or Linux use `.venv/bin/` instead of `.\.venv\Scripts\`. The first start runs the migrations, builds the network, generates the synthetic history and trains model v1. It takes about a minute. Later starts are fast.

Frontend, from `sentinel/frontend`:

```powershell
npm install
npm run dev
```

Open http://localhost:5180. The Vite dev server proxies `/api` to the backend on port 8100.

API docs (OpenAPI) are at http://localhost:8100/api/docs.

### Demo accounts

Three local accounts are seeded on first boot: an admin, a controller and an analyst. The admin login is set by `SENTINEL_BOOTSTRAP_ADMIN_EMAIL` and `SENTINEL_BOOTSTRAP_ADMIN_PASSWORD` in [backend/.env.example](backend/.env.example); the controller and analyst accounts are listed in `DEMO_USERS` in [backend/app/bootstrap.py](backend/app/bootstrap.py). They exist for local demos only. Change them, or set `SENTINEL_SEED_DEMO_USERS=false`, before running anywhere shared.

| Role | Can do |
|---|---|
| Admin | Everything, plus users, model retrain and activation, audit log |
| Controller | Work cases, apply mitigations, inject and end disruptions |
| Analyst | Read only: dashboards, shipments, cases, analytics, models |

### Docker

```powershell
docker compose up --build
```

This runs PostgreSQL 16, the API and the web app behind nginx on http://localhost:8080. See [docs/deployment.md](docs/deployment.md). The compose setup has not been run yet because Docker wasn't available on the build machine; the local stack above is what has been tested.

## Tests

| Suite | Command | Result |
|---|---|---|
| Backend (pytest: unit, integration, API, engine) | `pytest` in `backend` | 39 passed, 93% line coverage |
| Backend lint | `ruff check app tests` | clean |
| Frontend type check | `npm run typecheck` | clean |
| Frontend unit (Vitest) | `npm test` | 12 passed |
| End to end (Playwright, live stack) | `npm run e2e` | 5 passed |

Details in [docs/testing.md](docs/testing.md).

## Documentation

| Doc | What's in it |
|---|---|
| [Problem statement](docs/problem-statement.md) | The 20 DHL problems looked at, the research behind them, why this one was picked |
| [Product requirements](docs/prd.md) | Users, goals, requirements, success measures |
| [Architecture](docs/architecture.md) | Components, data flow, simulation, ML and planner design, diagrams |
| [Database](docs/database.md) | Tables, keys, relationships, migrations |
| [API](docs/api.md) | Every endpoint, auth, errors, streaming |
| [Setup](docs/setup.md) | Install, environment variables, resetting data |
| [Testing](docs/testing.md) | What is tested and the latest results |
| [Deployment](docs/deployment.md) | Docker, nginx, CI, production checklist |
| [Limitations](docs/limitations.md) | What's simplified, what isn't verified, what comes next |

## Screenshots

| | |
|---|---|
| ![Login](docs/screenshots/01-login.png) | ![Shipments](docs/screenshots/03-shipments.png) |
| ![Shipment detail](docs/screenshots/04-shipment-detail.png) | ![Planner](docs/screenshots/05-recovery-planner.png) |
| ![Exceptions](docs/screenshots/06-exceptions.png) | ![Case](docs/screenshots/07-exception-detail.png) |
| ![Disruptions](docs/screenshots/08-disruptions.png) | ![Analytics](docs/screenshots/09-analytics.png) |
| ![Risk model](docs/screenshots/10-risk-model.png) | ![Admin](docs/screenshots/11-admin.png) |

## Stack

FastAPI, SQLAlchemy 2, Alembic, SQLite or PostgreSQL, scikit-learn, NumPy, bcrypt and JWT on the back end. React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts and Leaflet on the front end. pytest, Vitest, Testing Library and Playwright for tests. Docker, nginx and GitHub Actions for delivery.
