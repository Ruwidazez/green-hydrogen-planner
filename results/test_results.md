# Chapter 5 — Automated test results

**Summary:** 23 total test cases, 22 passed, 1 failed.

## Results by test level

| Type | Total | Passed | Failed |
|---|---:|---:|---:|
| Unit | 5 | 5 | 0 |
| Integration | 8 | 8 | 0 |
| System | 7 | 6 | 1 |
| User Acceptance | 3 | 3 | 0 |

## Test case details

| ID | Type | Test case | Input | Expected result | Actual result | Status | Time (ms) | Date | Tested by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC01 | System | Login with valid account | Correct username and password | Access granted with the correct role. | Access granted with the admin role. Access granted with the planner role. Access granted with the viewer role. | PASS | 4054.00 | 2026-11-23 | Rawida (automated run) |
| TC02 | System | Login with invalid account | Wrong password | Access denied with an error message. | Access denied; no authenticated user returned. Invalid username/password denied; generic sign-in error shown. | PASS | 8483.00 | 2026-11-23 | Rawida (automated run) |
| TC03 | Integration | Import valid dataset | CSV with all required columns | Records stored and summary displayed. | 3 valid hourly rows imported; insertion summary displayed. 2 hourly records inserted; reimport skipped both duplicates. | PASS | 4643.00 | 2026-11-23 | Rawida (automated run) |
| TC04 | Integration | Import invalid dataset | CSV with a missing column or malformed content | File rejected with an error message. | Missing required columns message shown; 0 weather records stored. Invalid dataset rejected; 0 weather records stored. | PASS | 14256.00 | 2026-11-23 | Rawida (automated run) |
| TC05 | Integration | Preprocess missing values | Dataset with bounded missing values | Missing values handled; no empty values remain. | 1 missing values filled and 0 hours dropped for a 1-hour gap. 2 missing values filled and 0 hours dropped for a 2-hour gap. 3 missing values filled and 0 hours dropped for a 3-hour gap. 0 missing values filled and 4 hours dropped for a 4-hour gap. 0 missing values filled and 5 hours dropped for a 5-hour gap. | PASS | 4309.00 | 2026-11-23 | Rawida (automated run) |
| TC06 | Integration | Train forecasting model | 17,544 real NASA hourly records for Duqm | Models saved; MAE, RMSE and R² measured and displayed. | Model Training page displayed metrics for 4 model rows. 4 models and 4 files saved from 17,544 real Duqm rows; 13,766 training and 3,442 test rows. Solar RF MAE 0.011353, RMSE 0.029210, R² 0.982612; wind RF MAE 0.171899, RMSE 0.230703, R² -0.171016. | PASS | 20582.00 | 2026-11-23 | Rawida (automated run) |
| TC07 | Integration | Generate forecast | Horizon of 7 days using trained models | Forecast chart and table displayed and stored. | Forecast page displayed the stored 168-row, 7-day forecast. 7-day forecast run 1 stored 168 hourly rows. | PASS | 9726.00 | 2026-11-23 | Rawida (automated run) |
| TC08 | Unit | Invalid scenario parameters | Electrolyzer capacity of zero or negative | Validation error; simulation does not run. | Zero electrolyzer capacity rejected; 0 scenarios and runs saved. | PASS | 3686.00 | 2026-11-23 | Rawida (automated run) |
| TC09 | System | Run simulation | Valid saved scenario and forecast | Results stored; storage stays between its minimum and capacity. | 1 run and 24 hourly steps saved; 17666.7 kg H2; storage-full 37.5%. | PASS | 3686.00 | 2026-11-23 | Rawida (automated run) |
| TC10 | User Acceptance | Compare scenarios | Two saved simulation runs | Comparison chart and table displayed. | 2 saved runs compared in 4 charts and 2 result tables. | PASS | 2309.00 | 2026-11-23 | Rawida (automated run) |
| TC11 | Unit | Generate recommendations | Run with curtailment above the R1 threshold | Recommendation R1 displayed with a priority. | R1 triggered at 10.1% versus 10.0%; priority Medium. | PASS | 2.00 | 2026-11-23 | Rawida (automated run) |
| TC12 | User Acceptance | Export report | Completed simulation run | Report file downloaded with results and recommendations. | CSV export contains saved run 1 and 24 matching hourly steps. PDF export contains 3 pages, at least 2 embedded charts and saved run 1. Reports page showed Export PDF and Export CSV actions for the saved run. | PASS | 10470.00 | 2026-11-23 | Rawida (automated run) |
| TC13 | System | Restricted function | Viewer tries to import a dataset | Access denied. | Access denied shown to viewer on the import page. Access denied shown to viewer on the training page. Access denied shown to viewer on the forecast page. Access denied shown to viewer on the simulation page. Access denied shown to viewer on the compare page. Access denied shown to viewer on the settings page. | PASS | 8751.00 | 2026-11-23 | Rawida (automated run) |
| TC14 | Integration | Import raw NASA POWER file | Unedited NASA CSV with text header | Header skipped, columns mapped, records stored. | 2 NASA-format hourly records imported; text header was skipped. | PASS | 881.00 | 2026-11-23 | Rawida (automated run) |
| TC15 | Integration | Dataset with many gaps | More than 20% missing values | Warning shown; import continues only after confirmation. | Missing-data confirmation shown; 3 rows imported after explicit consent. Confirmation required; 3 records stored only after matching bytes and location. | PASS | 4680.00 | 2026-11-23 | Rawida (automated run) |
| TC16 | Unit | Hydrogen calculation | 52 MWh to electrolyzer; SEC = 52 kWh/kg | Exactly 1,000 kg of hydrogen produced. | 1000.0 kg produced from 52.0 MWh at 52 kWh/kg. | PASS | 2.00 | 2026-11-23 | Rawida (automated run) |
| TC17 | Unit | Electrolyzer minimum load | Available power below 10% of rated capacity | No hydrogen produced; energy counted as curtailed. | 0.0 kg produced; 4.9 MWh curtailed below the 5.0 MW minimum load. | PASS | 2.00 | 2026-11-23 | Rawida (automated run) |
| TC18 | Unit | Forecast horizon limits | Horizon of 0 and 8 days | Validation message; no forecast stored. | 5 invalid horizon inputs rejected; 0 forecasts stored. | PASS | 865.00 | 2026-11-23 | Rawida (automated run) |
| TC19 | System | Model acceptance | Real Duqm dataset with chronological test set | RF RMSE lower than baseline for both targets; solar R² ≥ 0.70. | Solar RF RMSE 0.029210 vs baseline 0.034399, R² 0.982612 (PASS); wind RF RMSE 0.230703 vs baseline 0.206579 (FAIL); overall TC19 FAIL. | FAIL | 5.00 | 2026-11-23 | Rawida (automated run) |
| TC20 | Integration | Configure rule threshold | Administrator sets R1 threshold to 5% | New threshold used in next run; change stored with user and time. | Next run triggered R1 at threshold 5.0%; parameter updated by user 1 at 2026-11-23T08:27:01.753748+00:00 UTC. | PASS | 862.00 | 2026-11-23 | Rawida (automated run) |
| TC21 | User Acceptance | View history | Planner opens the history page | Saved forecasts and runs listed, newest first. | Viewer history listed 2 saved runs newest first (Run 2, then Run 1). Planner history listed 2 saved runs newest first (Run 2, then Run 1). | PASS | 4512.00 | 2026-11-23 | Rawida (automated run) |
| TC22 | System | Simulation performance | One real historical year (8,760 hourly steps) | Simulation completes in under 5 seconds. | 8,760 real hourly steps; 10 runs mean 0.033512 s, max 0.035099 s; 2,929,068.900 kg H2. | PASS | 370.00 | 2026-11-23 | Rawida (automated run) |
| TC23 | System | Account lockout | Five consecutive wrong passwords | Account locked for 15 minutes. | Account locked after 5 failures for 15 minutes; recovered after expiry. | PASS | 2449.00 | 2026-11-23 | Rawida (automated run) |
