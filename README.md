# Green Hydrogen Planner

AI-Based Renewable Energy Optimization and Green Hydrogen Supply Chain Simulation
System, following the updated approved Chapter 4 and build brief.

## Current scope: Phase 2 — Data (ready for review)

Implemented: exact 11-table SQLite schema, repeatable Duqm/default seeding,
bcrypt login, role permissions, account lockout, inactivity timeout, themed
Streamlit navigation and honest later-phase page shells. Phase 2 adds genuine
NASA POWER downloads, administrator CSV preview/validation/cleaning, atomic
weather imports and vectorized capacity-factor Equations 4.1–4.4.
Forecasting, simulations, reports and editable settings are **not implemented
yet**. No fake datasets, model results or simulation KPIs are supplied. Stop here
for Phase 2 review; Phase 3 requires separate approval.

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
No chart-export capability is claimed in Phase 2.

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
src/                           Reserved processing modules for later phases
pages/                         One presentation-only file per page
models/                        Saved models (later phase, excluded from Git)
data/app.db                    Local runtime database (excluded from Git)
data/sample/                   Genuine raw/combined NASA CSV and provenance
scripts/                       NASA downloader, preview launcher, later shells
tests/                         Isolated pytest/component tests
results/                       Measured evaluation output in Phase 6
logs/app.log                   Rotating diagnostics, no credentials
backups/                       Phase 5 backup destination
docs/APPROVED_DECISIONS.md      Explicit user-approved design clarifications
docs/DEFECTS.md                 Defect register
```

`artifacts/hydrogen-planner` is preview registration scaffolding; the running
application is Python Streamlit at the repository root, not the scaffold's
unused React files. The Node workspace, API and canvas scaffolds are not part of
the approved application's runtime. No PostgreSQL schema was created or used.

## Backup and operating procedures

Backup implementation arrives in Phase 5: a manual button copies the SQLite
database and saved models into a timestamped backup; model retraining will first
perform an automatic backup. Weekly backups are an operator procedure, **not a
scheduler**. Once available, an administrator should create and verify a manual
backup weekly, keep a copy outside the application host, and retain a known-good
copy before restoring. Until Phase 5, do not treat backup placeholders as working.

## Design and reproducibility

NASA weather timestamps retain local solar time (LST), not Oman civil time.
Future lag features must use elapsed hours, not row offsets. Security/audit
timestamps use explicit UTC ISO 8601 offsets and are distinct from weather time.
The approved schema is unchanged; it does not snapshot every historical
parameter set, a known reproducibility limitation for the report.

## Git and deployment

Commits are local only. GitHub connection/pushing waits until the Phase 1 review.
Do not deploy: mutable SQLite/model persistence in a published environment must
be resolved with the owner first.

## Screenshots

Placeholder: add approved screenshots after each phase review.
