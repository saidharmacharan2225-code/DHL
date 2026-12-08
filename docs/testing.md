# Testing

## Latest results

Run on Windows 11, Python 3.13, Node 20.18, against the code in this folder.

| Suite | Command | Result |
|---|---|---|
| Back end: unit, integration, API, engine | `python -m pytest --cov=app` (in `backend`) | 39 passed, 93% line coverage |
| Back end lint | `ruff check app tests` | no issues |
| Front end type check | `npm run typecheck` | no errors |
| Front end unit | `npm test` | 12 passed in 3 files |
| End to end against the running stack | `npm run e2e` | 5 passed (Microsoft Edge) |
| Production build | `npm run build` | builds |

Not run here: the Docker image builds, the compose stack on PostgreSQL, and the GitHub Actions workflow. Docker isn't installed on the build machine. See [limitations.md](limitations.md).

## Back end

Tests use a fresh temporary SQLite database per session, with the simulation loop off and a smaller history (1,200 shipments) so training is quick. They go through the real app, migrations and bootstrap, not mocks.

**API and security** (`tests/test_api.py`)
- Health and Prometheus metrics respond.
- Wrong password gets 401; login is rate-limited after 8 attempts.
- Every protected route needs a token; validation errors use the error envelope.
- Role checks: analysts get 403 on writes; controllers can't manage users.
- User lifecycle: create, duplicate email refused, role change, deactivate, deactivated user can't log in, admin can't demote themselves.
- Shipment list filters, sorting and paging; detail by id and tracking number.
- Mitigation: options come back ranked by score with the top one recommended and a keep-the-plan baseline; analysts can't apply them (403); applying one returns the predicted risk and records a mitigation action; an unknown option and a delivered shipment both get 409.
- Exception workflow: assign acknowledges, illegal transitions get 409, closing needs a resolution code, reopen works, notes are saved, everything lands in the audit log.
- Injecting a disruption raises the risk of shipments routed through that hub.
- Every analytics endpoint returns well-formed data (rates between 0 and 1, lanes sorted by late rate, results labeled as simulated).
- Model list and retrain; notifications; stream tickets are single-use; network and status endpoints.

**Engine** (`tests/test_engine.py`)
- 30 ticks of 4 simulated hours: the clock moves exactly, shipments get delivered with arrival, delay and a final `delivered` event, no delivered shipment keeps an open case, new deliveries become training data, and tick and event messages are emitted.
- All generated history arrived before the simulation clock starts (no future dates in analytics).

**Model** (`tests/test_ml.py`)
- Feature vector has the right length and sensible values.
- The late label on each training snapshot matches the grace-window definition.
- Training on 1,200 shipments beats AUC 0.75 on held-out shipments, delay predictions are never negative, and explanations name a driver that raises risk.

**Serverless mode** (`tests/test_serverless.py`)
- The on-demand ticker does nothing until a tick is due, then advances by the elapsed time, capped.
- A stream ticket can't be used as an access token, an access token isn't a stream ticket, and expired tickets are refused.
- A snapshot is copied in only when there's no database yet; it never overwrites a running one.
- The active model is found by file name when its stored path came from another machine.

**Routing and world** (`tests/test_routing_and_world.py`)
- Haversine distance against a known city pair.
- Every hub can reach every other.
- Express routes only use air and road; economy prefers cheaper modes.
- Yen's k-shortest paths are distinct and in cost order.
- A penalty on a hub steers routes around it.
- Remaining-plan hours add up; emissions order air > road > rail > ocean per tonne-km.
- The hidden ground truth produces more delay under disruption and with missing documents.
- Drafted shipments are internally consistent (times, legs, cost, CO2e).

## Front end unit tests

Vitest with Testing Library and jsdom.

- API client: sends the bearer token, turns the error envelope into an `ApiError` with the request ID, reports network failures plainly, builds query strings without empty values.
- Formatters: percentages, UTC handling of API timestamps, relative times both ways, weights and money.
- UI kit: risk badges always include a text label, status pills read as words, pagination shows the right range and disables Next on the last page.

## End-to-end tests

Playwright drives a real browser against the real API and Vite dev server (`frontend/e2e/control-tower.spec.ts`). Start the API first; Playwright starts Vite itself if it isn't running. It uses Edge by default; set `E2E_BROWSER_CHANNEL=chrome` or `chromium` to change that.

1. A wrong password shows an error and stays on the login page.
2. The overview shows live KPIs and the live indicator connects to the event stream.
3. Searching finds a shipment and its detail page explains the risk.
4. A controller assigns an exception to themselves and adds a note, and both show up on the case.
5. An analyst sees the read-only note on the disruptions page instead of the inject form, and no Administration link.

## Manual checks done in the browser

Beyond the automated tests, I walked through the app with the stack running and checked:

- The map, KPIs and live feed update every tick without reloading.
- Applying a reroute on a critical shipment dropped its risk right away and the next ticks kept it low.
- Ending and injecting disruptions changes hub colors and risk on affected shipments.
- Exception SLA countdowns run on the real clock.
- Analytics show no dates later than the simulation clock.
- The planner check described in the [PRD](prd.md#success-measures): all 13 critical shipments got options; 9 had one that brought risk under the threshold.

## Regenerating screenshots

With both servers running: `node e2e/screenshots.mjs` from `frontend`. It signs in with the seeded admin and writes `docs/screenshots/01-login.png` to `11-admin.png`.
