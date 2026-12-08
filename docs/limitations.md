# Limitations and next steps

## About the data

- **All operational data is synthetic.** Shipments, customers, carriers, lanes, prices, disruptions and outcomes come from the simulator. Only the hub names and coordinates are real. Nothing here is DHL data, and the UI says so.
- **The model learns the simulator, not reality.** Its accuracy (ROC AUC 0.81 on held-out shipments) measures how well it recovers the hidden rules in `sim/groundtruth.py`. Real delays have causes the simulator leaves out (handling errors, weather that isn't tied to a hub, capacity bumps, holidays), so real accuracy would be different, and it would need real tracking history to train.
- **Emission factors are illustrative.** The per-mode grams of CO2e per tonne-km are in the range of published GLEC defaults but are not a certified calculation. Real reporting would use the GLEC Framework or ISO 14083 with actual fuel and load data.
- **Costs are made up.** Lane prices and the $85 customs pre-clearance fee are placeholders.
- **Historical shipments have no tracking events.** They exist for training and analytics; only live shipments have an event timeline.

## About the design

- **The Vercel demo resets.** It runs on serverless instances that start from a bundled snapshot and keep changes only in their own `/tmp`. Changes vanish when an instance is recycled, and two instances can drift apart. A hosted database would fix this.
- **One process.** The simulation engine and the event bus run inside the API process, so the API must run as a single worker. Scaling out would mean moving the engine to its own worker, the bus to Redis or PostgreSQL `LISTEN/NOTIFY`, and the login rate limiter and stream tickets to a shared store.
- **Two clocks.** Shipments run on an accelerated simulation clock (20 minutes per 2-second tick) while case SLAs run on the real clock. This is on purpose (an SLA has to mean real minutes for the person working it) and the UI labels both, but it can confuse at first: a shipment can travel for days while its case is minutes old.
- **Explanations are approximate.** Group occlusion shows how much each group of features moves the score when set to a typical value. It is quick and readable but ignores interactions between groups; SHAP values would be more exact and slower.
- **Planner search is limited.** It tries k-shortest paths from the next reroutable hub plus one time-first search, not every possible plan. It doesn't model capacity on the new route, booking cut-offs or split shipments.
- **Tokens live in session storage.** That's safer than local storage and avoids CSRF, but an XSS bug could still read them. An httpOnly cookie with CSRF protection would be stronger.
- **No password reset by email, no SSO, no MFA.** Admins create users and set their first password.
- **Light theme only.**

## Not verified

- **Docker and compose.** The Dockerfiles, nginx config and compose file haven't been built or run, because Docker wasn't available. The first build may need fixes.
- **PostgreSQL.** The migrations and queries were written to be portable (SQLAlchemy, JSON columns, batch-mode Alembic), but every test ran on SQLite.
- **CI.** The GitHub Actions workflow has not run. It also needs `sentinel/` to be its own repository, or the workflow moved (see [deployment.md](deployment.md#ci)).
- **Browsers.** End-to-end tests ran in Microsoft Edge only.
- **Load.** No load test beyond the default 160 live shipments and a few browser sessions.

## Next steps

1. Run the Docker stack and CI, fix what breaks, and run the test suite against PostgreSQL.
2. Move the engine and event bus out of the API process so the API can scale.
3. Add customer-facing delay notices: when a shipment's predicted ETA moves past its promise, draft a message for the controller to approve.
4. Track whether flags were right: compare each case's risk at open with what actually happened, and show precision of the queue over time.
5. Replace occlusion with SHAP for explanations.
6. Add capacity and cut-off times to the planner.
7. Add dark mode, SSO and MFA.
