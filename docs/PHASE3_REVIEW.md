# Phase 3 review — Model

Phases 1 and 2 are approved. Phase 3 is ready for review; Phase 4 is not started.
No deployment or GitHub push was performed. The five requested presentation
corrections are included. The three reference images were used for layout only.

## Real Duqm training, 22 Nov 2026

Source: existing main WEATHER_DATA, 17,544 real NASA hourly observations,
01 Jan 2023, 00:00 LST through 31 Dec 2024, 23:00 LST. No data was replaced.

- First 336 rows excluded for incomplete elapsed-hour features.
- 17,208 feature-complete rows.
- First 80%: **13,766 training rows**; last 20%: **3,442 test rows**.
- Test period: **10 Aug 2024, 14:00 LST – 31 Dec 2024, 23:00 LST**.
- Random Forest: 200 estimators, random_state=42, n_jobs=-1.
- Measured four-model training + backup + persistence: **8.727 seconds**,
  one measurement, not the later Phase 6 ten-run benchmark.

| Target | Algorithm | MAE | RMSE | R² | Active |
|---|---|---:|---:|---:|---|
| Solar CF | Random Forest | 0.011353 | 0.029210 | 0.982612 | Yes |
| Solar CF | Linear Regression | 0.017375 | 0.034399 | 0.975885 | No |
| Wind CF | Random Forest | 0.171899 | 0.230703 | -0.171016 | No |
| Wind CF | Linear Regression | 0.157488 | 0.206579 | 0.061080 | Yes |

**TC19: FAIL.** Solar RF meets its R² target and improves on baseline RMSE;
wind RF does not beat the baseline. UC04 correctly activates Linear Regression
for wind. No metric, data or acceptance criterion was adjusted.

Seven-day forecast saved using solar model 1 and wind model 4:
**01 Jan 2025, 00:00 LST – 07 Jan 2025, 23:00 LST**, 168 hourly rows.
This historical-outlook period follows the dataset, not the current date.
Capacity factors are bounded [0,1]. Forecast hydrogen is an estimate before
storage/demand dispatch; it is not a Phase 4 simulation.

## Implementation

- Shared training/inference features use actual elapsed hours, including full
  t−335…t−168 means; gaps remain missing rather than shifting lag meanings.
- Four immutable model artifacts and four audited MODEL_RUN rows per training;
  one active model per target, by lowest RMSE. Ties select the baseline.
- SQLite backup API plus model archive before fitting; failure aborts training.
- Previous models survive failures; selection and metrics commit together.
- Training page: actual split counts, four metrics, exact TC19 outcome,
  grouped RMSE, RF importance and first test-week actual/predicted charts.
- Forecast page: location, 1–7 day slider, saved power/H2 charts and rows,
  canonical ISO/LST CSV, reload persistence.
- Dashboard uses the actual saved forecast, including read-only viewer access.
- No schema additions, future weather, external AI services or forecast
  horizon extensions. Manual Backup button remains Phase 5.

## Review checklist

1. Cold-open `/model-training`, `/training`, `/import-data`, `/import`, `/app`
   while signed out: only Sign in, no discovered page-file sidebar.
2. Sign in as admin. Inspect sidebar: Duqm and tagline have separate spacing.
3. Dashboard dates: `01 Jan 2023, 00:00 LST` and
   `31 Dec 2024, 23:00 LST`, each on one line.
4. Import a sample in preview only: complete irradiance/wind axis titles;
   temperature value and °C stay together. Existing data need not be reimported.
5. Model Training: four measured metrics above, RF active for solar, baseline
   active for wind; TC19 failure explicit. Switch Solar/Wind diagnostics.
6. Optional deliberate **Train models**: creates backup before retraining and
   four new rows, retaining old files/metrics. Reload/navigate back: metrics stay.
7. Forecast: inspect saved seven-day run and CSV; optionally generate a one-day
   forecast, expecting 24 rows. Switch to seven days, expecting 168 rows.
8. Viewer sees Dashboard, History and Reports only. Training/Forecast direct
   access is denied; viewer Dashboard can read the latest forecast.
9. At phone width, open/close sidebar and review cards, controls and charts.

## Verification and limitations

The full foundation/data/model run passed 129 pytest checks. After the final
chart regression was added, all 12 Phase 3 checks passed again; the current
suite contains 130 checks. The changed data/model modules also passed a targeted
87-check run before that final addition. All automated
test writes use temporary databases. Coverage includes elapsed-hour gaps,
no future inputs, boundaries, persisted reports and forecast page generation,
backup failure, rollback/preservation, minimum data, permissions and horizons.
Python compilation passed. The service restarted cleanly.

Browser verification covered cold signed-out `/model-training`, `/training`
and `/import-data` redirects, viewer-only navigation and in-session restricted
access, admin metrics/forecast charts, and desktop/390px branding/date cards.
One first cold load displayed a transient Streamlit “Page not found” dialog
over Sign in; this did not recur in a second fresh context. No raw file list
was displayed. Cold full reloads create a new Streamlit session and therefore
require sign-in again. Browser table rows are virtualized; the 168-row count
was verified independently through database reads and component tests.

The exact approved schema intentionally has no historical parameter snapshots.
Power areas use current capacities, explicitly labelled; saved available power
and H2 remain unchanged. Audit timestamps show UTC, weather/forecast timestamps
show LST. Model files and database/backups are private local runtime files,
excluded from Git; local commits alone do not back them up. Published storage
remains undecided and no publishing was attempted.
