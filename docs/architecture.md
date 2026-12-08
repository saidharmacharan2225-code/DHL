# Architecture

## Overview

```mermaid
flowchart LR
  subgraph Browser
    UI[React app<br/>TanStack Query, Leaflet, Recharts]
  end
  subgraph Edge
    NG[nginx<br/>static files + /api proxy]
  end
  subgraph API["FastAPI process (one worker)"]
    R[REST routes /api/*]
    S[SSE /api/stream]
    BUS[(Event bus)]
    ENG[Simulation engine loop]
    RISK[Risk scoring + case opening]
    PLAN[Mitigation planner]
    ML[Predictor<br/>HistGradientBoosting]
    RT[Router<br/>Dijkstra / Yen k-shortest]
  end
  DB[(SQLite or PostgreSQL)]
  FS[(Model store<br/>joblib bundles)]

  UI -- HTTPS JSON + Bearer JWT --> NG --> R
  UI -- EventSource with one-time ticket --> NG --> S
  R --> DB
  ENG -- every 2 s --> DB
  ENG --> RISK --> ML
  RISK --> DB
  ENG --> BUS --> S
  R --> BUS
  R --> PLAN --> RT
  PLAN --> ML
  ML --> FS
```

In development there is no nginx: the Vite dev server serves the front end on port 5180 and proxies `/api` to uvicorn on 8100.

## Back end

The back end lives in `backend/app`, one folder per layer.

| Folder | What it holds |
|---|---|
| `core/` | Settings (`SENTINEL_*` env vars), JSON logging, password hashing and JWT, login rate limiter, stream tickets, the event bus, metrics counters |
| `db/` | SQLAlchemy models and session; SQLite gets WAL mode and foreign keys turned on |
| `sim/` | The world: hub and lane data, the hidden ground-truth delay model, shipment generation, history generation, the tick engine |
| `ml/` | Feature extraction, training, the `Predictor` with batched explanations |
| `services/` | Routing, risk scoring and case opening, mitigation options and apply, training and model registry |
| `api/` | Routes, auth and role dependencies, audit helper |
| `bootstrap.py` | Runs migrations, seeds users and network, generates history, trains v1 |
| `main.py` | App factory, middleware, error handlers, lifespan that starts the engine |

### Startup

```mermaid
sequenceDiagram
  participant U as uvicorn
  participant B as bootstrap
  participant DB
  participant T as training
  participant E as engine
  U->>B: lifespan start
  B->>DB: alembic upgrade head
  B->>DB: seed hubs, lanes, users (if empty)
  B->>DB: generate 6,000 historical shipments (if empty)
  B->>T: train v1 if no model exists
  T->>DB: register ModelVersion, mark active
  U->>E: warm start (160 live shipments, 3 disruptions)
  U->>E: start async loop (tick every 2 s in a worker thread)
```

First boot takes about 50 seconds, mostly history generation and training. After that, startup only loads the active model.

### The simulation and why it has a hidden ground truth

Real shipment data isn't available, so the app needs a world it can trust. `sim/groundtruth.py` holds the rules that decide how late each leg actually runs and whether customs holds a shipment. Those rules are hidden from the model: it only sees what an operator could see (route, modes, congestion, disruptions nearby, carrier reliability, document status, schedule slack). That means the model's accuracy is measured against a known truth instead of being asserted.

The leg delay is drawn from a logistic chance of slipping and an exponentially distributed size of slip, plus a little everyday noise. The chance rises with hub congestion, disruption severity, low carrier reliability and peak season, with a different base per mode. Customs holds are more likely and longer when documents are incomplete or the destination hub is disrupted. Grace windows are 3, 6 and 12 hours for express, standard and economy, and buffers between promise and plan are drawn per service level. The overall late rate comes out around 22%.

History is generated with the same rules, then shifted so every historical shipment arrived before the simulation clock starts. Live shipments are spawned to keep about 160 active.

Each tick (2 seconds of real time, 20 minutes of simulated time):

1. Move the clock; start, end and drift disruptions; update hub congestion.
2. Advance each active shipment through its state machine: booked, in transit, at hub, in customs, out for delivery, delivered. Write a tracking event for each change.
3. Score every active shipment in one batch, with explanations.
4. Open cases for shipments at or above the threshold; close cases on delivered shipments.
5. Spawn new shipments to replace delivered ones.
6. Commit, then publish `tick`, `shipment.event` and `exception.*` messages on the bus.

A tick for 160 shipments takes about 0.08 seconds.

### Running on a serverless host

On Vercel the same code runs in `on_demand` mode. Instead of a background loop, each request first runs one tick covering the wall time since the last one (capped at 30 ticks' worth), and the event stream runs a tick whenever 2 quiet seconds pass. A lock makes sure only one tick runs at a time. Cold instances start from the snapshot in `backend/seed/` instead of generating history and training. Stream tickets are signed tokens with a 60-second expiry rather than entries in memory, so any instance can redeem them.

### Two clocks

Shipments, ETAs and analytics run on the accelerated simulation clock. Case workflow (opened, acknowledged, resolved, SLA due) runs on the real wall clock, because a 30-minute response SLA has to mean 30 real minutes for the person working the queue. The UI says which clock each time uses.

### Risk model

```mermaid
flowchart LR
  H[Delivered shipments<br/>historical + live] --> SNAP[Snapshot at several<br/>points in each journey]
  SNAP --> F[30 features]
  F --> C[Classifier<br/>P late beyond grace]
  F --> Rg[Regressor<br/>remaining delay hours]
  C --> M[Metrics, calibration,<br/>permutation importance]
  C & Rg --> BUNDLE[joblib bundle<br/>+ ModelVersion row]
```

- **Training data.** Each delivered shipment is turned into several snapshots (at booking and at points along the route), each with the features an operator would have seen at that moment and the outcome that followed. This teaches the model to score shipments at any stage, not just at booking.
- **Features** (30, in `ml/features.py`), grouped for explanation:
  - route: remaining modes, legs, planned hours, distance
  - cargo: weight, value, service level, commodity
  - customs: cross-border, documents complete, customs pending, customs risk
  - congestion: max, mean and destination congestion on the remaining route
  - disruption: max severity and count of disrupted hubs ahead
  - carrier: lowest reliability on the remaining legs
  - schedule slip: slack hours (promise minus now minus remaining plan)
  - peak season
- **Models.** scikit-learn `HistGradientBoostingClassifier` and `HistGradientBoostingRegressor`. The 80/20 split is by shipment (`GroupShuffleSplit`), not by snapshot, so the test set never shares a journey with training. An earlier version split by snapshot, which leaked and reported an AUC of about 0.90; the grouped split is the honest number.
- **Explanations.** Group occlusion: for each feature group, replace its values with the training median and see how much the probability moves. Done in one batched predict call for all shipments in a tick.
- **Model v1 on the held-out test set** (10,611 training and 2,650 test snapshots from 6,000 shipments): ROC AUC 0.813, PR AUC 0.643, Brier 0.129, precision 0.65 and recall 0.43 at the 0.5 cut, precision in the top 10% riskiest 0.73 (against a late base rate of 0.23, so about 3.2 times better than picking at random), remaining-delay MAE 7.5 hours. The simulator's delays are deliberately noisy (random slips that no feature can foresee), so there is a ceiling on how well any model can do here.
- **Registry.** Each training run writes a joblib bundle and a `model_versions` row with metrics, calibration bins and importance. A new version is activated on its own only if its AUC is within 0.01 of the active one; admins can activate any version by hand.

### Mitigation planner

```mermaid
flowchart TD
  A[Risky shipment] --> AN[Anchor: next hub it can be rerouted from]
  AN --> K1[Yen k-shortest paths<br/>weights from controller sliders<br/>+ disruption and congestion penalty]
  AN --> K2[Time-first search<br/>express upgrade, mostly air]
  A --> CU[Customs pre-clear<br/>if cross-border and documents incomplete]
  K1 & K2 & CU --> SC[Score each option with the model<br/>as if applied now]
  SC --> D{Worse than keeping<br/>the current plan?}
  D -- yes --> X[Drop]
  D -- no --> RK[Normalize time, cost, CO2e, risk<br/>weighted score, mark Pareto set]
  RK --> UI[Ranked options in the UI]
  UI -- Apply --> AP[Replan legs, update ETA, cost, CO2e<br/>log MitigationAction, update case, audit]
```

The routing graph is built from the `lanes` table and cached. Costs per option use the lane's price per kg; CO2e uses tonne-kilometres times an emission factor per mode (air 602, road 74, rail 22, ocean 11 g CO2e per tonne-km, illustrative values in the range of published GLEC defaults). Customs pre-clearance is offered when a cross-border shipment has incomplete documents. It costs a flat $85 and marks the documents complete, which removes most of the customs risk.

### Real-time updates

- The engine publishes to an in-process, thread-safe pub/sub bus. Each SSE connection gets its own queue.
- The browser can't send an `Authorization` header with `EventSource`, and putting a JWT in a URL leaks it into logs. So the client first calls `POST /api/auth/stream-ticket` (with its JWT), gets a short-lived single-use ticket, and opens `/api/stream?ticket=...`.
- On each `tick`, the front end invalidates every React Query query marked `meta.live`, so visible data refreshes without polling. The stream reconnects with backoff if it drops.
- nginx turns off proxy buffering for `/api/stream` so events arrive immediately.

### Security

- bcrypt password hashes; HS256 JWT with expiry; tokens in `sessionStorage`.
- Login rate limit of 8 attempts per minute per client; unknown emails still run a hash check so response time doesn't reveal which accounts exist.
- Roles enforced on the server by `require_roles`; the UI hides controls a role can't use, but the API is the real check.
- Security headers on every response (`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`) and a request ID.
- Production mode refuses to start with the default JWT secret.
- All writes audited.

## Front end

| Folder | What it holds |
|---|---|
| `src/lib/` | API client with error type and 401 handling, auth context, SSE stream provider, formatters, shared types |
| `src/components/` | UI kit (buttons, inputs, badges, cards, tables, pagination, states), layout with sidebar and notifications, network map, chart helpers |
| `src/pages/` | One file per route, lazy loaded |

Design choices:

- Fonts: Space Grotesk for headings, IBM Plex Sans for text, IBM Plex Mono for codes and numbers.
- Colors: ink navy and paper neutrals with a teal brand color (`#0B7A75`). Chart series use a validated categorical set (`#257de0`, `#f47230`, `#00b894`). Status colors always come with a text label.
- Three elevation levels (base, elevated, floating) with soft tinted shadows.
- Animations only on `transform` and `opacity`.
- Map tiles from OpenStreetMap, desaturated with a CSS filter so data stands out. The tile URL is configurable with `VITE_MAP_TILE_URL`.

## Data flow for one at-risk shipment

The numbers below are an illustration, not a recorded run.

```mermaid
sequenceDiagram
  participant E as Engine tick
  participant M as Model
  participant DB
  participant Bus
  participant UI as Controller UI
  E->>M: score batch (features at sim now)
  M-->>E: 0.87 late risk, top driver customs
  E->>DB: update shipment, open case (critical, SLA 30 min)
  E->>DB: notification to controllers and admins
  E->>Bus: tick, exception.opened
  Bus-->>UI: SSE events
  UI->>UI: refetch live queries, bell shows new alert
  UI->>DB: GET mitigation options
  UI->>DB: POST mitigate (customs pre-clear)
  DB-->>UI: risk 0.87 to 0.21, case moves to mitigating
```
