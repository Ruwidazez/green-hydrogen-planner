# Phase 4 review — Simulation

Date: 22 November 2026. Phases 1–3 were approved before this work.
Stop here for the user's review. No Phase 5 work, GitHub push or deployment.
Updated Chapter 4 and `APPROVED_DECISIONS.md` remain authoritative.

## Delivered

- Global responsive corrections were completed and browser-verified **before**
  Phase 4 implementation. Complete KPI values/units and single-line dates,
  word-boundary labels, full button text and 44px touch targets, reflowing
  columns, balanced four-card grids, shared chart title/legend bands and
  word-wrapped chart titles. RF is explicitly teal `#0F766E`, Linear Regression
  grey `#94A3B8`, keyed by algorithm name.
- Validated immutable scenarios; editing means saving a new record. Percentages
  convert to kg at the boundary. Save alone does not run. Forecasts must exist
  at the same location; run-time completeness and hourly continuity are checked.
- Database-free hourly dispatch using scenario capacities and saved capacity
  factors. Start-of-hour storage production limit, minimum-load recheck,
  reserve-protected demand withdrawal, balances and six result KPIs.
- New runs evaluate current stored, validated thresholds with strict R1–R4
  comparisons and actual evidence/units, ordered high → medium → low. Approved
  R4 wording recommends storage capacity or hydrogen demand/offtake, not a
  larger electrolyzer. No-trigger output saves no fictional rule.
- Summary, every step and messages persist atomically with scenario/forecast,
  user and UTC run timestamp. Retrieval preserves stored results/messages.
  Curtailment share is derived from stored steps, with zero-energy share 0%.
- Thin protected Simulation, Compare and History entry points. Viewer History
  inspects inline without restricted links or actions. Mutation and comparison
  services independently enforce current stored role/account-lock policy.
- Dashboard has independent forecast/simulation provenance, real latest
  simulation KPIs, daily hydrogen/demand and stored advice.

## Measured checks

`python -m pytest -q`: **161 passed in 138.30 seconds**.
All automated test writes used isolated temporary databases.
After the final cosmetic fixes, the affected component/responsive modules passed
again: **16 passed in 24.12 seconds**.

| Coverage | Result |
|---|---|
| TC08 finite/range/type validation | Rejected zero/negative capacities, bad SEC, nonfinite values, booleans, invalid percentages/storage ordering |
| TC09 dispatch and persistence | 24/168-hour saved runs; bounds and energy/hydrogen/storage/demand balances checked numerically |
| TC10 compare | 2–4 distinct runs accepted; duplicate/1/5+ selections rejected; unequal periods disclosed |
| TC11 recommendations | Strict equal-threshold nontrigger, priorities, actual evidence, corrected R4 and changed thresholds verified |
| TC13 role restrictions | Page guards and service save/run/compare deny viewers; read-only inline History allowed |
| TC17 minimum load | Below-minimum off, exact-minimum on; storage-limited below-minimum off; no later offtake headroom |
| TC21 History | Newest-first requests/runs, filters, saved-run inspection and viewer-safe details verified |
| Atomicity | Injected mid-step and recommendation-insert failures rolled back the entire new run |
| Historical integrity | Changed defaults/thresholds and new scenario versions did not alter stored steps/KPIs/messages |
| Rerun behavior | Save-only remained unrun; ordinary reruns/navigation did not duplicate scenarios/runs |
| Responsive components | CSS/figure assertions plus signed-in visual checks; details below |

TC19's genuine Phase 3 failure is unchanged; no retraining or forecasting
modifications were made. TC12 report export and settings UI remain Phase 5.

### Actual TC22: genuine historical year

Command: `python scripts/benchmark_simulation.py --year 2023 --location 1`.

- Source: **8,760 real WEATHER_DATA records**, 01 Jan–31 Dec 2023, contiguous
  hourly NASA LST capacity factors from the existing Duqm data.
- Ten dispatch-core measurements: **mean 0.055716 s; maximum 0.066958 s**.
- **PASS**: every measurement under five seconds. Source loading completes
  before the timed call; no database calls occur in the hourly loop.
- Calculated historical-year production: **2,929,068.899914 kg**.
- SQLite opened read-only; no source writes and no annual FORECAST_RUN.
  Application/schema forecast limits remain **1–7 days**.
- The pytest 8,760-step test is supplemental synthetic regression coverage,
  **not** the claimed real-data benchmark.

### Backed-up real-forecast smoke review

Created a consistent SQLite/model backup before review:
`backups/hydrogen_20261122T090600_9351fd01.tar.gz`.
The review used a separate ignored copy at
`generated-artifacts/phase4/review.db`, never test writes to `data/app.db`.

Input was the already-saved real seven-day forecast (168 hours). Each scenario
used PV 100 MW, wind 100 MW, minimum load 10%, SEC 52 kWh/kg, reserve 10%,
initial storage 50%, demand 8,000 kg/day. Only the listed capacity changed.

| Scenario | ELZ MW | Storage kg | H2 kg | Utilization % | Unmet kg | Curtailed MWh | Curtailment % | Storage-full % | Rules |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Base | 50 | 20,000 | 65,133.72 | 40.32 | 0 | 1,188.25 | 25.97 | 0 | R1 |
| Small electrolyzer | 25 | 20,000 | 60,915.33 | 75.42 | 0 | 1,407.61 | 30.77 | 0 | R1 |
| Large storage | 50 | 60,000 | 83,183.79 | 51.49 | 0 | 249.65 | 5.46 | 0 | None |

These are calculated review measurements, not UI fixtures or hardcoded values.
The review copy is disposable/private (it contains copied account hashes);
it is excluded from Git and deployment. Normal preview is restored to the
working database after verification, so it may honestly show no saved runs.
Post-review checks confirmed the original schema hash, all weather/model/forecast
content hashes and all listed source counts unchanged. The normal working
database still has no scenarios or simulations; the real review runs exist only
in the isolated copy.

## Visual verification

Existing Dashboard, Model Training and Forecast were inspected signed-in at
1366×900, 900×900 and 390×844 before simulation implementation:

- Full values/units/dates, complete Generate forecast label and no page-level
  horizontal overflow verified at all widths.
- Initial browser review found long phone titles clipping and a toolbar
  overlapping titles. Shared title wrapping and hidden read-only toolbars fixed
  both; targeted phone/intermediate verification passed.
- RMSE colors were confirmed by algorithm name. Legends/axes remained separate.
- A standalone full-width forecast-total card on Dashboard is intentional:
  it is in a separate forecast section, not an orphan in the weather-card grid.

Final isolated-copy browser journey passed for planners/viewers across
1366×900, 900×900 and 390×844: save-only, no rerun duplicate, explicit run,
retained selection after navigation, 2–4-run Compare, filtered inline History,
Dashboard provenance and viewer URL denial. All changed charts rendered with
separate title/legend/axes, full KPI values/units and no page-level horizontal
overflow. Run simulation text fitted at phone width.

The review identified integer IDs formatted with `.0`, uneven intermediate-width
simulation card rows, and insufficient space before the daily chart. Follow-up
fixes format IDs/horizons as integers and use a single responsive six-card grid
with lower spacing. These small fixes were confirmed by focused component/CSS
regressions, not another full browser pass.

## Review checklist

- [ ] Sign in as planner; open Simulation and choose an existing forecast.
- [ ] Change capacities/SEC/storage percentages; save. Confirm no run yet.
- [ ] Select the saved scenario and forecast; review the displayed saved inputs.
- [ ] Run explicitly. Confirm six KPIs, power flow, storage reserve/capacity,
      hourly demand met/unmet, recommendation priority and hourly table.
- [ ] Change an input but do not save; confirm Run still uses displayed **saved**
      inputs. Load/edit a template, save again, and confirm the older run is intact.
- [ ] Navigate away/back and select an older saved result.
- [ ] Compare 2–4 runs; review unit-separated charts and actual LST storage lines.
- [ ] Browse History and filter by site/user/scenario; inspect a run.
- [ ] As viewer, inspect History inline; confirm no save/run/compare or forbidden
      links. Direct Simulation/Compare URLs must deny access.
- [ ] Check Dashboard's separate forecast/simulation run IDs and daily view.
- [ ] Review desktop, intermediate and phone sizing, including long values.
- [ ] Approve Phase 4 or request changes. Phase 5 stays blocked until approval.

## Limitations and source control

- The exact eleven-table schema and columns remain unchanged. Scenario inputs
  are versioned by new rows, not overwritten. No historical system-parameter
  snapshots or request-token columns were introduced.
- Replay receipts are process-local and bounded (4,096 successful actions),
  not durable cross-restart idempotency. Every mutation is gated by an explicit
  Streamlit submission; reruns are read-only.
- A form not yet saved may return to defaults after leaving the page. Saved
  scenarios/results remain available, and selected saved runs persist through
  in-session navigation. Full browser reload requires sign-in, as before.
- Normal forecast generation remains 1–7 days and existing forecast CSV remains.
- Local commits: `55951c5` responsive presentation first; `027a049` scenarios,
  dispatch, rules, atomic persistence and benchmark. UI/handoff commit is listed
  in the final delivery and local `git log`.
