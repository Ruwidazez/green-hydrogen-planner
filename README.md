# Green Hydrogen Planner

AI-Based Renewable Energy Optimization and Green Hydrogen Supply Chain Simulation
System, following the updated approved Chapter 4 and build brief.

## Current scope: Phase 1 — Foundation

Implemented: exact 11-table SQLite schema, repeatable Duqm/default seeding,
bcrypt login, role permissions, account lockout, inactivity timeout, themed
Streamlit navigation and honest page shells. Data ingestion, equations,
forecasting, simulations, reports and editable settings are **not implemented
yet**. No fake datasets, model results or simulation KPIs are supplied.

Viewer access is limited to Dashboard, History and Reports. Planner access
additionally includes Forecast, Simulation and Compare. Only administrators
can access Import Data, Model Training and System Settings.

## Install and run (Python 3.11)

```bash
pip install -r requirements.txt
python database/seed.py
streamlit run app.py
```

Seeding is repeatable and does not reset passwords, failed-login counters or
edited parameter values. The database is not seeded automatically on startup.

In Phase 2 the full requested sequence will be:

```bash
pip install -r requirements.txt
python database/seed.py
python scripts/download_nasa.py
streamlit run app.py
```

The NASA downloader is currently only a reserved module, **not a working script**.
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
No chart-export capability is claimed in Phase 1.

## Tests

```bash
python -m pytest -q
```

Phase 1 covers TC01, TC02, TC13 and TC23, plus database constraints, seed
idempotence, transactions, timeout and page components. All test data uses
temporary databases, never `data/app.db`. The remaining academic test cases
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
data/sample/                   Raw NASA files in Phase 2
scripts/                       Preview launcher and reserved later scripts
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
