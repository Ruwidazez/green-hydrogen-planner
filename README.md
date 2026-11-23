# Green Hydrogen Planner

Green Hydrogen Planner is a role-based Streamlit application for exploring renewable-powered hydrogen production at Duqm, Oman. It uses hourly NASA POWER weather observations, trained solar and wind capacity-factor models, saved forecasts, and storage-constrained hydrogen simulations. Simulation reports export saved results; they do not recalculate or alter historical runs.

## Features by role

| Role | Access |
|---|---|
| Viewer | Dashboard, History, and Reports. Read-only access to saved results; no forecast, comparison, or simulation controls. |
| Planner | Viewer pages plus Forecast, Simulation, and Compare Scenarios. |
| Administrator | All planner pages plus Import Data, Model Training, and System Settings. Can manage users, parameters, and backups. |

All users sign in with a username and password. Passwords are stored as bcrypt hashes. Accounts are temporarily locked after five consecutive incorrect passwords, and idle sessions expire after 30 minutes.

## Main capabilities

- **Weather data:** Review and import raw NASA POWER or compatible hourly CSV data. Validation and cleaning are shown before records are saved. The shipped sample files cover Duqm for 2023–2024.
- **Model training:** Train Random Forest and Linear Regression models for solar and wind capacity factors, review chronological test metrics, and inspect first-week diagnostics and feature importance. A database/model backup is created before training.
- **Forecasting:** Generate and save hourly forecasts for one to seven days using the active models.
- **Hydrogen planning:** Save scenarios and run hourly electrolyzer, storage, and demand calculations against a selected saved forecast. Results include KPIs, hourly steps, and R1–R4 recommendations.
- **Comparison and history:** Compare saved runs without re-running them; filter and inspect saved results.
- **Reports and settings:** Export a saved run as a three-page PDF or CSV. Administrators can edit system parameters, manage accounts, and create backups.

NASA weather timestamps and forecast hours use **local solar time (LST)**. Audit and run timestamps use UTC.

## Technology stack

The package versions below match `requirements.txt`.

| Package | Version |
|---|---:|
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

Python 3.11 or newer is required. SQLite is accessed through Python's built-in `sqlite3` module.

## Install and run

From the project root with Python 3.11 or newer:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python database/seed.py
bash scripts/run_streamlit.sh
```

The launcher binds to `0.0.0.0` and uses the `PORT` environment variable; it defaults to port 5000. To run Streamlit directly instead:

```bash
python -m streamlit run app.py --server.port 5000
```

Seeding initializes the local SQLite database and demo accounts. It does not download or import weather data. Sign in as an administrator and import `data/sample/nasa_power_19.6600_57.7000_2023-2024_combined.csv` from **Import Data**, or download data with `python scripts/download_nasa.py`. The downloader requires network access to NASA POWER.

### Demo accounts

These development accounts are for local review only. Change their passwords before any shared or public use.

| Username | Password | Role |
|---|---|---|
| admin | `Admin@123` | Administrator |
| planner | `Planner@123` | Planner |
| viewer | `Viewer@123` | Viewer |

## Tests and evaluation

Run the complete automated test suite:

```bash
python -m pytest -q
```

Generate the Chapter 5 test-case report for TC01–TC23:

```bash
python scripts/run_tests.py
```

This runs the selected automated test cases and updates `results/test_results.csv` and `results/test_results.md`. The real-data acceptance and annual-performance cases require the populated Duqm database and saved model artifacts.

Generate model metrics, diagnostic charts, scenario comparisons, and timing results:

```bash
python scripts/evaluate.py
```

Evaluation requires the real Duqm weather records for 2024, the saved model batch and diagnostics, and saved seven-day forecast run 1. Evaluation scenario calculations are not saved to the main database. Outputs are written to `results/`.

## Known limitations

- The measured **TC19** result is mixed: the solar acceptance criterion passes, while the wind model does not meet its acceptance criterion. Results are reported as measured; they are not adjusted to make the test pass.
- A forecast begins one hour after the latest NASA observation in the database, not at the current date. With records through 31 Dec 2024, the first forecast hour is 01 Jan 2025, 00:00 LST.
- The approved database schema does not store a full parameter snapshot for every historical run. Existing saved results remain unchanged, but some current-parameter views cannot reproduce every historical configuration.

## Project structure

```text
README.md                      Project guide
requirements.txt               Pinned Python dependencies
app.py                         Authentication and hidden page router
.streamlit/config.toml         Streamlit configuration
database/
  schema.sql                   SQLite schema
  seed.py                      Repeatable local seed data
pages/                         Streamlit page entry points
src/
  domain.py                    Domain models and validation
  forecast_model.py            Feature engineering and model workflows
  simulation_engine.py         Hourly dispatch and saved-run operations
  recommendation_engine.py     R1–R4 rules
  report_generator.py          PDF and CSV reports
  ui/                          Shared page, chart, and form presentation
scripts/
  run_streamlit.sh             Application launcher
  run_tests.py                 TC01–TC23 result report
  evaluate.py                  Model, scenario, and timing outputs
  download_nasa.py             NASA POWER data downloader
  benchmark_simulation.py      Historical-year simulation benchmark
tests/                         Automated unit, integration, and page tests
docs/                          Design decisions and project documentation
results/                       Test reports and evaluation tables/charts
data/                          Local SQLite database and sample weather files
models/                        Locally saved model artifacts
backups/                       Database and model backup archives
artifacts/hydrogen-planner/    Replit preview registration for Streamlit
```

The API Server and Canvas workflows are separate workspace services; they are not used by the Python application.
