# Green Hydrogen Planner

AI-Based Renewable Energy Optimization and Green Hydrogen Supply Chain Simulation
System, following the updated approved Chapter 4 and build brief.

## Current scope: Phase 4 — Simulation (ready for review)

Implemented: exact 11-table SQLite schema, repeatable Duqm/default seeding,
bcrypt login, role permissions, account lockout, inactivity timeout, themed
Streamlit navigation and honest later-phase page shells. Phase 2 adds genuine
NASA POWER downloads, administrator CSV preview/validation/cleaning, atomic
weather imports and vectorized capacity-factor Equations 4.1–4.4.
Phases 1–3 are approved. Phase 3 adds elapsed-hour feature engineering,
Random Forest and Linear Regression training for solar/wind, persistent metrics
and diagnostics, automatic pre-training backups, and saved 1–7 day forecasts.
Phase 4 adds immutable saved scenarios, storage-constrained hourly dispatch,
atomic saved results and recommendations, 2–4-run comparison, read-only History
and real simulation Dashboard results. Shared responsive cards/buttons and
chart spacing are corrected across existing and new pages.
Reports and editable settings remain **not implemented**.
No fake datasets, model results or simulation KPIs are supplied.
Stop here for Phase 4 review; do not begin Phase 5 without approval.
See [Phase 4 review and measured results](docs/PHASE4_REVIEW.md).

Viewer access is limited to Dashboard, History and Reports. Planner access
additionally includes Forecast, Simulation and Compare. Only administrators
can access Import Data, Model Training and System Settings.

## Install and run (Python 3.11)

```bash
pip install -r requirements.txt
python database/seed.py
python scripts/download_nasa.py
streamlit run app.py
```

Seeding is repeatable and does not reset passwords, failed-login counters or
edited parameter values. The database is not seeded automatically on startup.

The downloader defaults to Duqm (19.66, 57.70), 2023–2024:

```bash
python scripts/download_nasa.py --latitude 19.66 --longitude 57.70 --start-year 2023 --end-year 2024
```

Each year is requested once from NASA POWER (RE community, LST). Original
response bytes are preserved separately in `data/sample/*_raw.csv`; the combined
CSV contains one column header and no NASA text preambles. A provenance JSON
records URLs, time, sizes and SHA-256 hashes. Service/network errors fail
explicitly; no synthetic fallback exists. Upload either an annual raw file or
the combined CSV; download alone never writes weather to the database.
On Replit the configured preview runs `bash scripts/run_streamlit.sh`, with its
port supplied by the preview service.

## Local demo accounts

| Username | Demo password | Role |
|---|---|---|
| admin | Admin@123 | Administrator |
| planner | Planner@123 | Planner |
| viewer | Viewer@123 | Viewer |

These are public development credentials, documented with the owner's approval.
Only salted bcrypt hashes (cost 12) are persisted. Never expose these accounts
publicly. No deployment is authorized.

Five consecutive wrong passwords lock an account for 15 minutes; even the
correct password is rejected while locked. Failed/locked/unknown accounts all
receive “Invalid username or password”. A successful login resets the counter.
An authenticated session expires after 30 minutes without app interaction.
A background check notices expiry within 30 seconds; background polling does
not extend the session. Reloading the browser can end a Streamlit session;
the user must sign in again.

## Exact dependency versions

| Technology | Version |
|---|---|
| Python | 3.11 (verified runtime: 3.11.14) |
| Streamlit | 1.67.0 |
| pandas | 3.1.1 |
| NumPy | 2.4.6 |
| scikit-learn | 1.9.1 |
| joblib | 1.6.0 |
| Plotly | 7.1.0 |
| bcrypt | 5.0.0 |
| ReportLab | 5.1.0 |
| pytest | 9.2.0 |
| Kaleido (future static chart export) | 1.5.1 |
| SQLite | Python built-in sqlite3; runtime version varies by Python build |

Kaleido requires a compatible Chrome/Chromium installation for PNG export.
No PNG chart-export capability is claimed yet.

## Importing weather (administrator only)

1. Sign in and open **Data & Model → Import Data**.
2. Select a stored location and upload a UTF-8 `.csv` no larger than 20 MiB.
3. Review validation, LST coverage, missing percentages, cleaning counts, mean
   weather, preview and the actual irradiance/wind charts. No rows are written
   during preview.
4. If any weather column is **more than 20% missing**, explicitly confirm the
   current file/location. Changing either clears consent, even when switching
   back. Exactly 20% does not require confirmation.
5. Press **Import weather data**. The result reports actual inserted and
   existing-timestamp skipped totals. Reruns do not repeat a write; deliberate
   reimport is available and never overwrites existing rows.
6. Open Dashboard to see current real database record count and LST coverage.

Raw NASA columns are `YEAR,MO,DY,HR,ALLSKY_SFC_SW_DWN,WS50M,T2M,RH2M`,
with an optional NASA preamble ending `-END HEADER-`. Generic columns are
`time,solar_irradiance,wind_speed,temperature,humidity`. Generic time must be
an hourly local-solar timestamp such as `2023-01-01T00:00:00`, without timezone
offsets; nonzero minutes/seconds, bad dates and malformed numbers are rejected.
Irradiance is 0–1,400 W/m², 50 m wind 0–40 m/s, humidity 0–100%; temperature
must be finite but has no invented design range. NASA −999 and empty/NA cells
are treated as missing, not range errors. NASA's hourly irradiance header uses
Wh/m²: energy over the one-hour interval is numerically equal to the average
W/m² used by the approved equations; source numbers are not rescaled.

Cleaning keeps the first duplicate timestamp, sorts chronologically and inserts
absent elapsed hours into the assessment grid. Missing percentages use this
deduplicated hourly grid, before interpolation (not the duplicate-weighted raw
row count). Only **whole bounded runs of up to three hours per column** are
interpolated in time. Longer and leading/trailing runs remain missing; unresolved
rows are dropped. A long run is never partially filled. More than 100 years of
coverage is rejected to bound hourly-grid memory usage; split longer archives.

Capacity factors use the current stored parameters, not hardcoded defaults.
Solar is clipped to [0,1]; wind is zero at/above cut-out, one at rated speed,
and cubic between cut-in and rated. Stored timestamps are canonical
`YYYY-MM-DDTHH:00:00` in LST, never timezone-converted.
Weather and capacity factors are validated and written in one parameterized
transaction. Only a location/timestamp conflict is skipped; other failures roll
back the whole batch. See [Phase 2 review](docs/PHASE2_REVIEW.md).

## Tests

```bash
python -m pytest -q
```

Foundation coverage remains TC01, TC02, TC13 and TC23, plus database constraints,
seed idempotence, transactions, timeout and page components. Phase 2 adds TC03,
TC04, TC05, TC14, TC15 and import-role TC13, equation/boundary tests, whole-gap
cleaning, malformed/oversized file rejection, consent invalidation, rerun
idempotence, non-destructive reimport and transaction rollback. All automated
test writes use temporary databases, never `data/app.db`. Measured results and
sample provenance are in `docs/PHASE2_REVIEW.md`. The remaining academic test cases
are deferred to their relevant phases. `scripts/run_tests.py` and
`scripts/evaluate.py` are reserved for Phase 6, not executable evaluation yet.

Phase 3 adds TC06, TC07, TC18, forecasting Equations 4.5–4.7 (TC16/TC17),
elapsed-hour lag/gap/leakage tests, saved-report component checks, service role
checks, backup failure handling and failed-training preservation. All automated
tests use temporary databases and synthetic **test fixtures only**. The separate
real-data training verification uses the main NASA database and is documented in
[Phase 3 review](docs/PHASE3_REVIEW.md), including the genuine **TC19 FAIL**.

## Training and forecasts

1. As administrator, open **Model Training**, choose Duqm and press **Train models**.
   A spinner remains visible until all four models have been fitted and saved.
2. Each target uses hour, day of year, month, hour/day sin/cos, lag 168 h, lag
   336 h, and the mean of t−335 through t−168 inclusive. No contemporaneous
   weather enters the feature set. Gaps are reindexed by elapsed hour, never
   bridged by row offsets. Incomplete feature windows are excluded, not filled.
3. At least 720 observed hours are required. The 80/20 split is applied after
   incomplete feature rows are removed. On the current 17,544-hour dataset this
   leaves 17,208 rows: 13,766 train and 3,442 test. Evaluation uses raw predictions;
   forecast outputs alone are clipped. Test diagnostics show the first 168
   held-out observations, and persist in each trusted local joblib artifact.
4. Every training attempt that reaches fitting first creates a SQLite-consistent
   database and model archive. If backup, fitting, saving or database insertion
   fails, the prior active models remain active. The four metrics and two active
   selections are committed together; unique model files are never overwritten.
   The lowest RMSE wins; exact ties select the baseline. A process-wide lock
   prevents overlapping training runs in the single-process Streamlit runtime.
5. As administrator or planner, open **Forecast**, select 1–7 days and press
   **Generate forecast**. Both active models are required. The forecast begins
   **one hour after the latest stored NASA record**, not today. With 2023–2024
   data, the first forecast hour is **01 Jan 2025, 00:00 LST**.
6. Missing lag windows fail explicitly. Successful forecasts save one request
   and 24–168 hourly rows in one transaction. The latest saved run reloads after
   navigation. Download CSV retains canonical timestamps labelled LST, full
   numerical values, capacity factors, saved available power and hydrogen.
7. Hydrogen is an unconstrained production estimate using default capacity,
   minimum load and SEC; storage/demand dispatch is calculated separately on
   the Simulation page using the selected saved scenario.
   Dashboard shows the saved forecast, including for viewers, but viewers
   cannot enter the Forecast page or generate forecasts.

**Known approved limitation:** the exact schema has no parameter snapshots.
Solar/wind power areas and capacity cards use current parameters; a separate
saved available-power line and hydrogen values retain original calculations.
This is disclosed rather than rewriting historical rows. NASA observation and
forecast times are LST; actual training/request audit timestamps are UTC.
Display dates use `01 Jan 2023, 00:00 LST`; storage and CSV use ISO 8601.

## Simulation, comparison and history

1. As planner or administrator, open **Simulation** and select a site. A saved
   same-location forecast is required. If absent, use the Forecast page; no
   forecasts are generated automatically.
2. Configure the two-column form, including SEC (kWh/kg), positive capacities,
   nonnegative daily demand and storage percentages. Press **Save as new
   scenario**. This only saves; it does **not** run. Percentages are validated
   and converted to kg: 0 ≤ minimum < initial ≤ capacity.
3. Use **Start from** to load a saved scenario for editing. Saving creates a new
   record rather than changing historical inputs. Forecast selection is validated
   but is not stored on SCENARIO, whose approved schema has no forecast column;
   each actual simulation links its chosen scenario and forecast.
4. Select **Saved scenario** and **Saved forecast**, review the displayed saved
   inputs, then explicitly press **Run simulation**. Unsaved form edits are not
   used. Available power is recomputed from the saved forecast capacity factors
   and scenario PV/wind capacities, never from the forecast's default power or H2.
5. For every hour, production is limited to start-of-hour tank headroom before
   demand, then the electrolyzer minimum is rechecked. Below minimum it is off;
   exactly minimum is allowed. Daily demand/24 is supplied without using the
   reserve. Later offtake cannot create earlier production headroom. All remaining
   renewable energy is curtailed.
6. Results show six KPIs, power flow, reserve/capacity storage lines, hourly
   demand met/unmet, stored priority advice, scenario inputs and every step.
   Storage-full share uses **post-demand** levels ≥99% of capacity. Zero
   available energy gives 0% curtailment share. The run, steps and advice commit
   together or not at all. Reruns/navigation do not create saves or runs.
7. Select any **Saved simulation run** to reload stored steps, KPIs and messages.
   Later parameter/threshold changes do not change historical outputs. New runs
   use current stored thresholds with strict comparisons, in high/medium/low
   priority order. With no triggered rules, the approved within-thresholds
   message is shown without saving a fictitious recommendation.
8. **Compare Scenarios** accepts 2–4 distinct saved runs, with side-by-side KPIs,
   separate kg/MWh/% grouped charts and actual-time saved storage lines.
   Unequal horizons/date ranges are disclosed; totals are not normalized or
   resampled. **History** filters by site/user/scenario and lists newest first.
   All roles may inspect saved simulations inline; viewers cannot open Forecast,
   Simulation or Compare pages, or call mutation/comparison services.
9. Dashboard independently identifies latest forecast and simulation provenance,
   with real stored simulation KPIs, daily production/demand and advice.
   If no simulation has been run, it honestly shows an empty simulation state.

Explicit-action replay receipts are bounded to the running process, scoped by
database/user/token. They do not add a schema column or promise deduplication
across server restarts. Saves/runs occur only on button/form submissions, never
from automatic reruns. Successful results also persist independently in SQLite.

Phase 4 regression coverage adds TC08–TC11, TC13, TC17, TC21 and a supplemental
8,760-step numerical speed regression. To measure **actual TC22**, read a complete
real historical year without writing a forecast:

```bash
python scripts/benchmark_simulation.py --year 2023 --location 1
```

The command opens SQLite read-only, validates 8,760 contiguous historical hours,
loads all capacity factors before timing, then measures ten database-free core
runs. It creates no one-year FORECAST_RUN and leaves the normal 1–7-day horizon
unchanged. It is not the deferred Phase 6 evaluation/export pipeline.

## Folder structure

```text
app.py                         Authentication gate and st.navigation
.streamlit/config.toml         Approved colors, uploads and safe errors
database/schema.sql            Exact Chapter 4 tables/columns
database/seed.py                Repeatable development seeding
src/config.py                  Defaults and paths
src/db.py                      DatabaseManager
src/auth.py                    User, bcrypt, lockout and session policy
src/access.py                  Per-page authorization boundary
src/dashboard.py               Dashboard presentation
src/domain.py                  Approved domain data contracts
src/ui/theme.py                Shared CSS, SVG and Plotly theme
src/forecast_model.py          Training, metrics, elapsed-hour features, prediction
src/electrolyzer.py            Pure forecast power/hydrogen conversion (UC06)
src/storage.py                 Reserve-protected HydrogenStorage
src/scenario_service.py        Authorized immutable scenario saves
src/simulation_engine.py       Pure dispatch, atomic runs, saved history/compare
src/recommendation_engine.py   Configurable strict R1–R4 rules
src/ui/model_pages.py          Training and forecast presentation
src/ui/simulation_pages.py     Simulation, Compare and viewer-safe History
src/ui/simulation_charts.py    Stored-step simulation and comparison charts
src/                           Other processing modules reserved for later phases
pages/                         One presentation-only file per page
models/                        Saved models and diagnostics (excluded from Git)
data/app.db                    Local runtime database (excluded from Git)
data/sample/                   Genuine raw/combined NASA CSV and provenance
scripts/                       NASA downloader, preview launcher, later shells
tests/                         Isolated pytest/component tests
results/                       Measured evaluation output in Phase 6
logs/app.log                   Rotating diagnostics, no credentials
backups/                       Automatic pre-training DB/model archives (excluded from Git)
docs/APPROVED_DECISIONS.md      Explicit user-approved design clarifications
docs/DEFECTS.md                 Defect register
```

`artifacts/hydrogen-planner` is preview registration scaffolding; the running
application is Python Streamlit at the repository root, not the scaffold's
unused React files. The Node workspace, API and canvas scaffolds are not part of
the approved application's runtime. No PostgreSQL schema was created or used.

## Backup and operating procedures

Automatic pre-training backup works in Phase 3. Each timestamped `.tar.gz` in
`backups/` contains a consistent `app.db` snapshot (SQLite backup API) and the
model directory. Backup failure stops retraining. First-ever training backs up
the database and an empty model directory. Archives can contain account hashes;
keep them private. The manual System Settings Backup button arrives in Phase 5.
Weekly backup is an operator procedure, **not a scheduler**. Weekly, with the
app stopped, copy the database and model directory together to a private archive;
after Phase 5 use the Backup button instead. Verify the archive contents, keep a
copy outside the host, and retain a known-good copy before restoring. Do not
delete model files referenced by historical forecasts. Restoring should be done
with the app stopped; retain the current DB/models before replacing both together.

## Design and reproducibility

NASA weather timestamps retain local solar time (LST), not Oman civil time.
Future lag features must use elapsed hours, not row offsets. Security/audit
timestamps use explicit UTC ISO 8601 offsets and are distinct from weather time.
The approved schema is unchanged; it does not snapshot every historical
parameter set, a known reproducibility limitation for the report.

## Git and deployment

Commits are local only. GitHub connection/pushing waits for the user to connect
the repository and authorize it.
Do not deploy: mutable SQLite/model persistence in a published environment must
be resolved with the owner first.

## Screenshots

Placeholder: add approved screenshots after each phase review.
