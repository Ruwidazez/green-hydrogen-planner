# Seven-day scenario comparison

- Input: the exact 168 hourly capacity factors stored in forecast run 1 (2025-01-01 00:00:00 through 2025-01-07 23:00:00 LST).
- Scenarios: Base (100 MW PV, 100 MW wind, 50 MW electrolyzer, 20,000 kg storage, 8,000 kg/day demand); Small electrolyzer changes only electrolyzer capacity to 25 MW; Large storage changes only storage capacity to 60,000 kg; Higher demand changes only daily demand to 16,000 kg/day.
- Hourly steps: 168 per scenario. No new forecast was generated.
- Current thresholds: r1_curtailment_pct=10, r2_unmet_kg=0, r3_min_utilization_pct=40, r4_storage_full_pct=20.
- KPI values are calculated with the current dispatch logic; recommendations use the current R1–R4 thresholds read at evaluation time.

| Scenario | Hours | PV capacity (MW) | Wind capacity (MW) | Electrolyzer capacity (MW) | Minimum load (%) | SEC (kWh/kg) | Storage capacity (kg) | Minimum storage (kg) | Initial storage (kg) | Daily demand (kg/day) | Total hydrogen (kg) | Electrolyzer utilization (%) | Unmet demand (kg) | Curtailed energy (MWh) | Curtailment share (%) | Storage full (%) | Recommendations triggered |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Base | 168 | 100.00 | 100.00 | 50.00 | 10.00 | 52.00 | 20,000.00 | 2,000.00 | 10,000.00 | 8,000.00 | 65,133.720 | 40.321 | 0.000 | 1,188.255 | 25.972 | 35.714 | R1 (medium): Curtailment share is 26.0% (above threshold 10.0%). Increase electrolyzer or storage capacity.; R4 (medium): Storage-full hours is 35.7% (above threshold 20.0%). Increase storage capacity or hydrogen demand (offtake). |
| Small electrolyzer | 168 | 100.00 | 100.00 | 25.00 | 10.00 | 52.00 | 20,000.00 | 2,000.00 | 10,000.00 | 8,000.00 | 60,915.335 | 75.419 | 0.000 | 1,407.611 | 30.766 | 0.000 | R1 (medium): Curtailment share is 30.8% (above threshold 10.0%). Increase electrolyzer or storage capacity. |
| Large storage | 168 | 100.00 | 100.00 | 50.00 | 10.00 | 52.00 | 60,000.00 | 6,000.00 | 30,000.00 | 8,000.00 | 83,183.792 | 51.495 | 0.000 | 249.651 | 5.457 | 0.000 | Within thresholds (none): The scenario operates within all configured thresholds. |
| Higher demand | 168 | 100.00 | 100.00 | 50.00 | 10.00 | 52.00 | 20,000.00 | 2,000.00 | 10,000.00 | 16,000.00 | 83,183.792 | 51.495 | 20,816.208 | 249.651 | 5.457 | 0.000 | R2 (high): Unmet demand is 20,816.2 kg (above threshold 0.0 kg). Increase storage or production capacity. |

Storage minimum and initial levels are derived from the current configured percentages. No evaluation scenarios or runs were saved to the main database.
