# Database

SQLAlchemy 2 models in `backend/app/db/models.py`, migrations in `backend/alembic/versions/`. The same migrations run on SQLite (local) and PostgreSQL (compose); Alembic runs in batch mode so column changes work on SQLite too. Migrations run on their own at startup (`bootstrap.run_migrations`), or by hand with `alembic upgrade head` from `backend/`.

All timestamps are stored as naive UTC. Shipment and tracking times are on the simulation clock; case workflow, notification, audit and user times are on the real clock (see [architecture.md](architecture.md#two-clocks)).

## Entity relationships

```mermaid
erDiagram
  users ||--o{ exception_cases : "assigned"
  users ||--o{ case_notes : "writes"
  users ||--o{ notifications : "receives"
  users ||--o{ audit_log : "acts"
  users ||--o{ mitigation_actions : "applies"
  users ||--o{ disruptions : "injects"
  hubs ||--o{ lanes : "origin / dest"
  hubs ||--o{ shipments : "origin / dest"
  hubs ||--o{ disruptions : "at"
  shipments ||--o{ tracking_events : "has"
  shipments ||--o{ exception_cases : "raises"
  shipments ||--o{ mitigation_actions : "receives"
  exception_cases ||--o{ case_notes : "has"
  exception_cases ||--o{ mitigation_actions : "resolved by"
```

## Tables

### users
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| email | varchar(254) | unique, indexed |
| full_name | varchar(120) | |
| role | varchar(20) | `admin`, `controller`, `analyst` |
| hashed_password | varchar(100) | bcrypt |
| is_active | bool | deactivated users can't log in and drop out of assignment lists |
| created_at, last_login_at | datetime | |

### hubs
| Column | Type | Notes |
|---|---|---|
| code | varchar(8) PK | IATA or port code, for example `FRA`, `SIN` |
| name, city, country, region | varchar | real place names |
| kind | varchar(10) | `air` or `sea` |
| lat, lon | float | real coordinates |
| congestion | float | 0 to 1, changed by the simulation each tick |

### lanes
Directed edges of the routing graph. Synthetic.

| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| origin_code, dest_code | FK hubs | indexed |
| mode | varchar(10) | `air`, `road`, `rail`, `ocean` |
| distance_km, transit_hours, cost_per_kg | float | |
| carrier | varchar(60) | fictional carrier name |
| reliability | float | 0 to 1, feeds the hidden delay model and the risk features |

### shipments
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| tracking_no | varchar(20) | unique, `SN` plus 10 digits |
| customer | varchar(80) | fictional, indexed |
| origin_code, dest_code | FK hubs | |
| service_level | varchar(12) | `express`, `standard`, `economy` |
| commodity | varchar(20) | |
| weight_kg, value_usd | float | |
| cross_border, docs_complete | bool | |
| status | varchar(20) | `booked`, `in_transit`, `at_hub`, `customs`, `out_for_delivery`, `delivered`; indexed |
| legs | JSON | list of legs (from, to, mode, carrier, planned departure and arrival, distance, cost, CO2e) |
| current_leg | int | |
| planned_departure, promised_eta, predicted_eta, actual_arrival | datetime | promised_eta indexed |
| delay_hours, delay_cause | float, varchar | set on delivery |
| risk_score, risk_band, risk_factors | float, varchar, JSON | latest model output; risk_score indexed |
| cost_usd, co2e_kg | float | current plan totals |
| mitigated | bool | a mitigation was applied |
| is_historical | bool | part of the generated training history rather than the live simulation |
| sim_state | JSON | the hidden ground truth for this shipment (actual leg delays, customs outcome). The API never returns it. |
| created_at, updated_at, last_scored_at | datetime | |

### tracking_events
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| shipment_id | FK shipments, cascade delete | indexed |
| ts | datetime | indexed; events are ordered by ts then id |
| event_type | varchar(30) | `booked`, `picked_up`, `departed`, `arrived`, `customs_entered`, `customs_hold`, `customs_cleared`, `out_for_delivery`, `delivered` |
| hub_code | varchar(8) | |
| description | varchar(255) | |

### disruptions
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| kind | varchar(20) | `weather`, `congestion`, `strike`, `customs_outage`, `capacity` |
| title, description | varchar, text | |
| hub_code | FK hubs | |
| lat, lon, radius_km | float | area of effect |
| severity | float | 0 to 1 |
| starts_at, ends_at | datetime | |
| active | bool | indexed |
| source | varchar(12) | `simulated` or `manual` |
| created_by | FK users, nullable | set for manual ones |

### exception_cases
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| shipment_id | FK shipments, cascade delete | indexed |
| status | varchar(15) | `open`, `acknowledged`, `mitigating`, `resolved`, `dismissed`; indexed |
| severity | varchar(10) | `low`, `medium`, `high`, `critical`; indexed |
| root_cause | varchar(20) | top risk driver when opened |
| risk_score_at_open | float | |
| summary | varchar(255) | |
| assignee_id | FK users, nullable | |
| opened_at, sla_due_at, acknowledged_at, resolved_at | datetime | real clock |
| resolution_code, resolution_note | varchar, text | required to close |

### case_notes
`id`, `case_id` (FK, cascade), `author_id` (FK users, null for system notes), `body`, `created_at`.

### mitigation_actions
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| shipment_id | FK shipments | |
| case_id | FK exception_cases, nullable | |
| kind | varchar(20) | `reroute` (including mode upgrades) or `customs_preclear` |
| option | JSON | the full option as shown to the user |
| risk_before, risk_after | float | |
| applied_by | FK users | |
| applied_at | datetime | |

### notifications
`id`, `user_id` (FK, cascade), `level` (`info`, `warning`, `critical`), `title`, `body`, `link`, `read` (indexed), `created_at`.

### audit_log
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| actor_id | FK users, nullable | null for system actions such as auto-opened cases |
| action | varchar(60) | `auth.*`, `user.*`, `case.*`, `shipment.mitigated`, `disruption.*`, `model.*`, `system.bootstrap`; indexed |
| entity_type, entity_id | varchar | |
| detail | JSON | before and after values where relevant |
| ip | varchar(64) | |
| created_at | datetime | indexed |

### model_versions
`id`, `version` (unique, `v1`, `v2`...), `algorithm`, `n_train`, `n_test`, `metrics` (JSON), `feature_importance` (JSON), `calibration` (JSON), `artifact_path` (joblib file in the model store), `is_active`, `trained_by`, `created_at`.

### system_state
Key and JSON value. Holds the simulation clock (`sim_clock`: current sim time and tick number) so the simulation resumes where it left off after a restart.

## Resetting local data

Stop the API, delete `backend/sentinel.db*` and `backend/model_store/`, and start it again. Bootstrap rebuilds everything from scratch.
