# API

Base path `/api`. Interactive OpenAPI docs are served at `/api/docs` and the schema at `/api/openapi.json`, so this page is an overview; the live docs have every field.

## Conventions

- **Auth.** `POST /api/auth/login` returns a JWT. Send it as `Authorization: Bearer <token>` on every other call except `/api/health` and `/api/metrics`. Tokens expire after `SENTINEL_JWT_EXPIRE_MINUTES` (120 by default).
- **Roles.** `R` = any signed-in user, `O` = admin or controller, `A` = admin only.
- **Paging.** List endpoints take `page` (from 1) and `page_size`, and return `{items, total, page, page_size}`.
- **Errors.** Always `{"error": {"code": "...", "message": "...", "request_id": "..."}}`. Validation errors (422) put the field errors in `message`. Every response carries an `X-Request-ID` header that matches the log line.
- **Clocks.** Shipment times are on the simulation clock (`GET /api/system/status` returns it). Case times are real UTC.

## Auth and users

| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/auth/login` | public | `{email, password}`. Returns `{access_token, expires_in, user}`. 401 on bad credentials, 429 after 8 attempts in a minute |
| GET | `/auth/me` | R | The current user |
| POST | `/auth/password` | R | `{current_password, new_password}`. New password: 10+ characters with letters and digits. 204 |
| POST | `/auth/stream-ticket` | R | Returns `{ticket, expires_in}`, a single-use ticket for `/stream`, valid 60 seconds |
| GET | `/users` | A | Paged list |
| GET | `/users/directory` | R | Active admins and controllers, for the assignee picker |
| POST | `/users` | A | `{email, full_name, role, password}`. 409 if the email exists |
| PATCH | `/users/{id}` | A | `{full_name?, role?, is_active?}`. Admins can't deactivate or demote themselves |

## Shipments

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/shipments` | R | Query: `q` (tracking number or customer), `scope` (`live`, `history`, `all`), `status` (a status, a comma list, or `active`), `risk_band` (comma list allowed), `service_level`, `origin`, `dest`, `customer`, `sort` (`risk`, `eta`, `created`, `value`, `tracking`, `delay`), `order` (`asc`, `desc`), paging |
| GET | `/shipments/customers` | R | Customer names for the filter |
| GET | `/shipments/{ref}` | R | By id or tracking number. Includes legs, tracking events, risk factors, predicted ETA and the open case id |
| GET | `/shipments/{ref}/actions` | R | Mitigations applied to this shipment |
| POST | `/shipments/{ref}/mitigation-options` | R | `{weight_time, weight_cost, weight_co2}` (0 to 1, defaults 0.5, 0.3, 0.2). Returns ranked options with `risk`, `eta_hours`, `cost_delta_usd`, `co2e_delta_kg`, `score`, `pareto`. 409 if the shipment is past the point of replanning |
| POST | `/shipments/{ref}/mitigate` | O | `{option_id, case_id?, weights...}`. Re-generates the options server-side, applies the chosen one, rescores, logs it and moves an open case to `mitigating`. Returns the applied option with new risk |

Options are rebuilt on the server when applying, so a client can't send a made-up route or price.

## Exceptions

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/exceptions` | R | Query: `status` (`active` default, `all`, or a comma list), `severity`, `root_cause`, `assignee` (`me`, `unassigned`), `q`, paging. Sorted by severity then SLA due |
| GET | `/exceptions/{id}` | R | Case with notes and mitigation actions |
| PATCH | `/exceptions/{id}` | O | `{status?, assignee_id?, unassign?, resolution_code?, resolution_note?}`. Invalid transitions return 409; closing without a resolution code returns 422. Assigning an open case acknowledges it |
| POST | `/exceptions/{id}/notes` | O | `{body}` |

Allowed transitions:

```
open         -> acknowledged, mitigating, resolved, dismissed
acknowledged -> mitigating, resolved, dismissed, open
mitigating   -> resolved, acknowledged
resolved     -> open
dismissed    -> open
```

Resolution codes: `rerouted`, `customs_cleared`, `customer_informed`, `carrier_escalated`, `false_alarm`, `delivered_on_time`, `delivered_late`, `other`.

## Network and disruptions

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/network/hubs` | R | Hubs with current congestion and disruption severity |
| GET | `/network/lanes` | R | Optional `mode` filter |
| GET | `/disruptions` | R | `active=true` by default, `active=false` for ended ones. Each includes the number of live shipments it touches |
| POST | `/disruptions` | O | `{kind, title, description?, hub_code, radius_km?, severity, duration_hours?}`. Kinds: `weather`, `congestion`, `strike`, `customs_outage`, `capacity`. Takes effect on the next tick |
| POST | `/disruptions/{id}/end` | O | Ends it now |

## Analytics

All computed from the database on each request.

| Method | Path | Notes |
|---|---|---|
| GET | `/analytics/overview` | KPI row: active, at risk, value at risk, open cases and SLA breaches, 30-day on-time rate, deliveries and CO2e, mitigations applied, counts by status and risk band |
| GET | `/analytics/trends?days=60` | Daily deliveries, late count, on-time rate (7 to 180 days) |
| GET | `/analytics/delay-causes?days=90` | Late deliveries by dominant cause |
| GET | `/analytics/lanes?limit=15&min_volume=20` | Lanes with the highest late rate, with volume, average delay and average CO2e |
| GET | `/analytics/emissions` | Delivered shipments grouped by their main mode: shipments, CO2e tonnes, grams per tonne-km |
| GET | `/analytics/risk-distribution` | Live shipments counted per 10% risk bucket |
| GET | `/analytics/service-levels` | Shipments, on-time rate and average cost by service level |

## Models

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/models` | R | All versions with metrics, calibration and importance |
| POST | `/models/retrain` | A | Starts training in the background on all delivered shipments and returns 202. A `model.trained` event follows. The new version is activated automatically only if its AUC is within 0.01 of the active one |
| POST | `/models/{version}/activate` | A | Makes that version the live scorer |

## Notifications, audit, system

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/notifications` | R | The caller's notifications; `unread_only` |
| GET | `/notifications/unread-count` | R | |
| POST | `/notifications/read` | R | Body: list of ids, or nothing to mark all read |
| GET | `/audit` | A | Paged; `action` prefix filter such as `case.` |
| GET | `/system/status` | R | Sim clock and tick, sim settings, active model version, stream client count, risk threshold |
| GET | `/health` | public | `{status, model_loaded}`; checks the database |
| GET | `/metrics` | public | Prometheus text format: request counts and latency, ticks, cases opened, mitigations |
| GET | `/stream?ticket=...` | ticket | Server-Sent Events, see below |

## Event stream

```
POST /api/auth/stream-ticket      -> {"ticket": "...", "expires_in": 60}
GET  /api/stream?ticket=...       -> text/event-stream
```

Each message is a plain `data:` line holding `{"type": ..., "data": {...}}`.

| Type | Data |
|---|---|
| `hello` | empty, sent on connect |
| `tick` | `{sim_now, tick, active, delivered_this_tick, at_risk, new_exceptions}` |
| `shipment.event` | `{id, tracking_no, event_type, hub, description, ts}` |
| `shipment.risk` | `{id, tracking_no, risk, band}` when a shipment changes risk band |
| `shipment.mitigated` | `{id, tracking_no, option, risk}` |
| `exception.opened` | `{id, severity, summary, shipment_id}` |
| `exception.updated` | `{id, status}` |
| `disruption.started`, `disruption.ended` | `{id, title, kind, hub, severity}` and `{id, title, hub}` |
| `model.trained`, `model.failed` | `{version, active, roc_auc}` or the error |

A comment line is sent after 15 quiet seconds as a keep-alive, and the stream asks clients to retry after 3 seconds if it drops. If the ticket is missing, used or expired the server answers 401 and the client fetches a new one.

## Example

```bash
TOKEN=$(curl -s localhost:8100/api/auth/login -H 'content-type: application/json' \
  -d '{"email":"<admin email>","password":"<admin password>"}' | jq -r .access_token)

curl -s "localhost:8100/api/shipments?risk_band=critical&page_size=5" -H "authorization: Bearer $TOKEN"

curl -s localhost:8100/api/shipments/SN0123456789/mitigation-options -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"weight_time":0.6,"weight_cost":0.2,"weight_co2":0.2}'
```
