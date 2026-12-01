# Green Hydrogen Energy Planner

The Green Hydrogen Energy Planner is a role-based Streamlit system for studying renewable-powered hydrogen production at Duqm, Oman. The Duqm case study combines hourly solar and wind weather data, capacity-factor forecasting, electrolyzer dispatch, hydrogen storage, daily demand, and operational recommendations.

Weather observations are from the **NASA POWER Project**. The included Duqm sample CSV files cover 2023–2024. Weather timestamps and forecast periods use NASA local solar time (LST); account, audit, and run timestamps use UTC.

## Pages and roles

The application has ten pages/routes: Sign in, Dashboard, Import Data, Model Training, Forecast, Simulation, Compare Scenarios, History, Reports, and System Settings.

| Role | Pages and permissions |
|---|---|
| Viewer | Dashboard, History, and Reports; read-only access to saved results. |
| Planner | Viewer pages plus Forecast, Simulation, and Compare Scenarios. Can save scenarios and run simulations. |
| Administrator | All pages. Can import weather, train models, manage parameters, create/reset/delete eligible accounts, and create backups. |

Passwords are stored as bcrypt hashes. Five consecutive failed sign-ins trigger a 15-minute lockout, and inactive sessions expire after 30 minutes. Simulation runs and their results are retained as an audit trail.

## Main features

- Import NASA POWER or compatible hourly CSV weather data with validation and duplicate detection.
- Train Random Forest and Linear Regression models for solar and wind capacity factors; view metrics, feature importance, and actual-versus-predicted charts.
- Create hourly forecasts from one to seven days using the active models.
- Save plant scenarios and simulate hourly electrolyzer, storage, and hydrogen-demand operation.
- View production, utilization, unmet demand, curtailment, and storage-full KPIs.
- Receive recommendations from rules R1–R4.
- Compare saved simulation runs without recalculating them.
- Browse saved forecast and simulation history.
- Export saved simulation runs as PDF or CSV.
- Manage system parameters, accounts, and database/model backups as an administrator.
- Delete unused scenarios and eligible accounts with confirmation; saved runs remain non-deletable.

## Technology stack

Package versions are pinned in `requirements.txt`.

| Package | Version |
|---|---:|
| Python | 3.11 or newer |
| Streamlit | 1.67.0 |
| pandas | 3.1.1 |
| NumPy | 2.4.6 |
| scikit-learn | 1.9.1 |
| joblib | 1.6.0 |
| Plotly | 7.1.0 |
| bcrypt | 5.0.0 |
| ReportLab | 5.1.0 |
| pytest | 9.2.0 |
| matplotlib | 3.11.2 |
| SQLite | Python standard-library `sqlite3` |

## Quick start

The launch scripts create and reuse a local `.venv`, install the pinned packages, seed safely, start Streamlit, and let Streamlit open the browser:

- **Windows:** double-click `run_windows.bat`.
- **macOS/Linux:** run `./run_mac_linux.sh` from the project directory.

Both scripts require Python 3.11 or newer. If a database file is missing or contains no application tables, the app initializes it with the Duqm location, default parameters, and three demo accounts. Existing database records, passwords, and parameter values are not reset. Seeding does not download or import weather data.

### Manual setup

On macOS/Linux, the equivalent setup is:

```bash
python3.11 -m venv .venv && source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

```bash
python database/seed.py && python -m streamlit run app.py
```

## Demo accounts

These accounts are for local evaluation only. Change the passwords before using the application in a shared environment.

| Username | Password | Role |
|---|---|---|
| admin | `Admin@123` | Administrator |
| planner | `Planner@123` | Planner |
| viewer | `Viewer@123` | Viewer |

## Examiner walkthrough

1. Sign in as **admin**. Open **Import Data** and import `data/sample/nasa_power_19.6600_57.7000_2023-2024_combined.csv`, then open **Model Training**.
2. Sign out and sign in as **planner**. Generate a forecast on **Forecast**.
3. On **Simulation**, save a scenario and run it. Open **Compare Scenarios** to compare saved runs, then **Reports** to export a run as PDF or CSV.
4. To test **Add**, create a user or save a scenario. To test **Update**, change an administrator parameter or reset a password. To test **Delete**, remove an empty user or an unrun scenario after confirming. Verify that self-deletion, deletion of the final administrator, users with linked saved records, scenarios with runs, and viewer deletion are blocked. Saved simulation runs cannot be deleted.

The approved schema does not record who created a scenario. Account deletion therefore checks the records linked to the user; unrun scenarios are treated as shared records.

## Tests and evaluation

Run the full automated test suite:

```bash
python -m pytest -q
```

Run the Chapter 4 TC01–TC23 measured test-case report:

```bash
python scripts/run_tests.py
```

Generate model metrics, diagnostics, scenario comparisons, and performance measurements:

```bash
python scripts/evaluate.py
```

The real-data evaluation requires the Duqm weather records, saved model artifacts, and saved seven-day forecast run 1. Evaluation scenario runs are not written to the main database.

## Measured results and limitations

- Model acceptance (TC19): solar Random Forest **R² = 0.983**; wind **R² = 0.061** and does not meet the acceptance criterion. The measured result is reported without adjusting data or changing the model to force a pass.
- The planned TC01–TC23 evaluation reported **22/23 passed**; TC19 is the wind-model failure.
- The one-year simulation benchmark completed in about **0.04 seconds** in the measured environment.
- A forecast starts one hour after the latest NASA record, not at the current date. With records through 31 Dec 2024, the first forecast hour is 01 Jan 2025, 00:00 LST.
- The approved schema does not store a complete parameter snapshot for each historical run and does not attribute saved scenarios to their creator.

## Project structure

```text
app.py                         Streamlit authentication and navigation
run_windows.bat                Windows first-run installer and launcher
run_mac_linux.sh               macOS/Linux first-run installer and launcher
.streamlit/                    Streamlit configuration
database/
  schema.sql                   Approved SQLite schema
  seed.py                      Idempotent Duqm/demo-data seeding
pages/                         Streamlit page entry points
src/
  db.py                        SQLite access and first-run initialization
  forecast_model.py            Model training and forecast generation
  simulation_engine.py         Hourly dispatch and saved-run operations
  recommendation_engine.py     R1–R4 rules
  report_generator.py          PDF and CSV exports
  ui/                          Page, chart, and form presentation
scripts/                       Import, evaluation, test-report, and launch tools
tests/                         Automated unit, integration, and page tests
docs/                          Design and project documentation
results/                       Measured test reports and evaluation outputs
data/sample/                   NASA POWER sample CSV files
models/                        Local model artifacts
backups/                       Local database/model backup archives
```

## Project credits

**Author:** Rawida (22S22408)

**Supervisor:** Preethy Kurian

**Institution:** Middle East College
