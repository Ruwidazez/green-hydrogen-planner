# Phase 2 — Data review

Status: implementation and automated verification complete; stop for user review.
The updated Chapter 4 and the unchanged approved decision record govern this
build. The root Python 3.11 / Streamlit / SQLite application remains the product.
No schema columns/tables, additional domain classes, alternate runtime,
deployment or GitHub push were introduced.

## Delivered

- Safe shared card/table/status formatting: missing, non-finite and boolean
  analytics display “—”; zero remains zero. This does not mutate observations,
  checkbox values or other meaningful controls.
- Branding-first, role-filtered sidebar with the exact reference groups:
  Overview (Dashboard); Data & Model (Import Data, Model Training, Forecast);
  Planning (Simulation, Compare Scenarios, History, Reports); Administration
  (System Settings). User, role and logout follow navigation. Direct-route and
  per-page authorization checks remain in force.
- Shared pale background, white rounded top-border KPI cards, teal selection,
  priority badges and Plotly template. The supplied images determine styling
  only, never data or model results.
- Vectorized EnergyCalculator Equations 4.1–4.4 with current stored parameters,
  validated settings, [0,1] solar clipping and precise wind boundary handling.
- Genuine annual NASA downloader and staged administrator NASA/generic import
  with validation, elapsed-hour cleaning, explicit high-missingness consent,
  real summaries/charts and atomic non-destructive persistence.

## Genuine sample provenance

Downloaded successfully on **2026-11-19 at 07:16 UTC**, using
`python scripts/download_nasa.py`. NASA POWER, Renewable Energy (RE) community,
Duqm **19.66° N, 57.70° E**, hourly **LST**, fields
`ALLSKY_SFC_SW_DWN,WS50M,T2M,RH2M`. No substitute weather source or synthetic
replacement was used.

Files in `data/sample/`:

| File suffix (prefix `nasa_power_19.6600_57.7000_`) | Bytes | SHA-256 of unchanged response |
|---|---:|---|
| `2023_raw.csv` | 304,364 | `343363175548660253d6f35aa2111e27652d5c682921b4b84e343e2a5ed2b185` |
| `2024_raw.csv` | 305,249 | `e88b29da7e7e8d830fe966af4bd66456824a0d3a56cfee96c97ba4b2e5ca7aac` |

The annual responses retain their original bytes and NASA preambles. The
`2023-2024_combined.csv` has one CSV column header and no repeated preambles;
weather values are unchanged. Its neighboring `.provenance.json` contains exact
request URLs, response sizes, hashes and download time. NASA labels hourly
irradiance energy as Wh/m²; over each one-hour interval the numeric value equals
the average W/m² required by the approved PV equation. No rescaling is applied.

### Measured real-data smoke check

Performed against a **temporary SQLite database**, not the development database:

| Check | Measured result |
|---|---|
| Source / cleaned hours | 17,544 / 17,544 |
| Coverage | 2023-01-01 00:00 → 2024-12-31 23:00 LST |
| Duplicate timestamps | 0 |
| Missing percentage | 0.0% in each of the four columns |
| Interpolated cells / dropped hours | 0 / 0 |
| Mean irradiance | 251.19 W/m² |
| Mean wind at 50 m | 6.37 m/s |
| Mean air temperature | 27.36 °C |
| Mean humidity | 63.85% |
| Preview duration | 0.263 s |
| Full revalidation + transaction duration | 0.368 s |
| First import | 17,544 inserted / 0 skipped |
| Repeat import | 0 inserted / 17,544 skipped |

These are single-run observations, not the ten-run Phase 6 performance study.
No model metrics or simulation performance are claimed.

## Automated verification

Command:

```bash
python -m pytest -q --junitxml=generated-artifacts/phase2-review/pytest.xml
```

**118 passed, 0 failed, 0 errors, 0 skipped in 69.35 seconds.**
All database writes in this suite use temporary seeded databases. The existing
foundation/security suite passes unchanged.

After the final sidebar/deep-link fixes, the affected page component suite was
rerun: **17 passed in 20.12 seconds**. The unchanged calculation, cleaning,
downloader and transaction checks retain the full-suite result above.

| Academic case | Verification |
|---|---|
| TC03 | Valid preview without writes; successful import; truthful totals and summary components |
| TC04 | Missing columns, invalid extension/size/CSV/numbers/timestamps/ranges rejected without writes |
| TC05 | Short bounded gaps filled; no partial fill of long runs; missing elapsed hours, leading/trailing gaps and duplicates covered |
| TC13 (import) | Viewer denied in permission and page-component tests; stricter viewer policy retained |
| TC14 | NASA preamble/date/weather mapping and atomic import |
| TC15 | >20% requires exact upload/site consent; exactly 20% does not; upload/location change invalidates consent |

Additional checks cover hand-calculated equations, wind boundaries,
solar clipping, current stored parameters, finite persisted values, repeat
imports, cross-location uniqueness, validation/database-trigger rollback,
display sentinels, exact navigation groups, preview/commit separation,
rerun idempotence and mocked downloader failure/byte-preservation behavior.

Generated JUnit output and browser test databases are ignored in Git/deployment.
The later `scripts/run_tests.py` academic CSV report and `scripts/evaluate.py`
remain Phase 6 shells; they were not represented as working deliverables.

## Browser verification

Verified in a real signed-in browser against a separate temporary SQLite
database; `data/app.db` was not modified, and the default preview environment
was restored afterward.

- **Desktop 1366×900:** brand above all exact groups, identity/logout below;
  shared KPI styling and safe empty values; genuine 2023 CSV preview and explicit
  8,760-row import; Dashboard coverage refreshed; explicit reimport skipped all
  8,760 rows without overwriting.
- **Missingness consent:** >20% blocked import until confirmed; changing the
  location and switching back cleared consent. The second test location remained
  empty. Synthetic test fixtures were isolated from genuine sample provenance.
- **Viewer:** only Dashboard/History/Reports links. Both an authenticated direct
  visit and a fresh `/import-data` visit followed by viewer login showed
  **Access denied**, without exposing import content.
- **Phone 390×844:** stacked controls, no page overflow, visible headings,
  working native sidebar expand/collapse, branding and navigation in order,
  functioning page link navigation and a visible logout button.
- **Honest shells:** Model Training and Simulation contain no metrics/charts.

The first pass found a hidden mobile sidebar control and incorrect active-link
colour. Both were fixed; the targeted follow-up verified the actual selected
link at **#F0FDFA** with **#0F766E** text/icon, logo above navigation, desktop
logout fully visible (y 644–684 in the 900 px viewport), a working 28×28 px phone
expand control and retained cold-route authorization. See defects D013–D015.
The import journey itself passed on the first pass and was not unnecessarily
rerun after the sidebar-only changes.

An enabled but unchecked confirmation checkbox on a changed location is
intentional: the administrator must be able to grant new consent; the Import
button remains disabled until then. Returning to an already-completed upload
retains its explicitly labelled previous result; use **Import this file again**
for a deliberate duplicate import.

## Phase 2 manual review checklist

1. Launch Preview, sign in as `admin` with the documented demo credentials.
   At 1366 px width, confirm logo/app name above all navigation and user/role/
   logout below it. Check the exact groups listed above and teal active link.
2. With no imported data, Dashboard must show zero rows and “—” dates, not raw
   Python/pandas sentinels. Other analytics remain honest empty states.
3. Open Import Data and select Duqm. Upload the supplied raw 2023 NASA file.
   Before import, review **8,760** cleaned rows, LST coverage, zero missingness,
   measured weather means, units, preview and actual amber/blue time series.
4. Click **Import weather data** once. On a fresh database expect 8,760 inserted
   and zero skipped. If records already exist, inspect the actual skip total.
   Navigate to Dashboard and confirm its real stored coverage.
5. Return to Import Data and deliberately reimport. Existing timestamps must
   not change; a complete duplicate file must insert zero and skip every row.
   Ordinary reruns must not repeat the write.
6. Upload the 2024 raw file, or the combined file. On a clean two-year dataset
   expect 17,544 total hours through 2024-12-31 23:00 LST. The combined file will
   skip any annual rows already imported.
7. Try a generic CSV with the five columns documented in README. Include a
   bounded one-to-three-hour gap; verify interpolation and count reconciliation.
   A four-hour gap must be dropped wholly, not partly filled. Leading/trailing
   missing cells must not be extrapolated.
8. Test >20% missing (empty cells or −999), then change the file or selected
   stored location. Consent must be explicit and clear on every such change.
   No invalid/missing-column/out-of-range file may write any rows.
9. At phone width, open the sidebar and confirm branding/navigation order;
   check that upload, preview and consent/import controls remain reachable.
10. Log in as planner, then viewer: planner must not see Import/Training/Settings;
    viewer sees only Dashboard, History and Reports. A viewer visiting
    `/import-data` directly must receive **Access denied** without import data.
11. Open Training, Forecast, Simulation, Compare, History, Reports and Settings.
    They remain phase-labelled shells without fake metrics/charts, training,
    dispatch, exports or editable settings.

## Local commits and stop boundary

- `a887f59` — safe display and branding-first role navigation.
- `d8f3b76` — validated NASA import, genuine samples, capacity factors and tests.
- `0cc6ee1` — browser-verified mobile sidebar, teal selection and protected deep links.
- The documentation handoff commit hash is supplied in the final handoff.

Phase 2 ends here. Training/forecasting (Phase 3), simulation/comparison/history
(Phase 4), reports/settings/backups (Phase 5) and full evaluation (Phase 6)
are intentionally not implemented. No Equations 4.5–4.7 or dispatch behavior
were added. Storage/deployment decisions remain deferred.
