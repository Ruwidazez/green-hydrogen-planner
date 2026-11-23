# Saved model evaluation

Metrics are the actual persisted values from the latest chronological 80/20 training batch. They are not retrained or rounded in the CSV.

- Source observations per target: 17,544
- Training rows: 13,766; test rows: 3,442
- First held-out test week shown in diagnostic charts: 10 Aug 2024 14:00–17 Aug 2024 13:00 NASA local solar time (LST), hourly

| Target | Algorithm | MAE (CF) | RMSE (CF) | R² | Active |
| --- | --- | --- | --- | --- | --- |
| Solar capacity factor | Linear Regression | 0.017375 | 0.034399 | 0.975885 | No |
| Solar capacity factor | Random Forest | 0.011353 | 0.029210 | 0.982612 | Yes |
| Wind capacity factor | Linear Regression | 0.157488 | 0.206579 | 0.061080 | Yes |
| Wind capacity factor | Random Forest | 0.171899 | 0.230703 | -0.171016 | No |

The four PNG charts plot the saved first 168 held-out observations and saved Random Forest feature importances. Forecast values are shown exactly as saved; they are not clipped or refit.
