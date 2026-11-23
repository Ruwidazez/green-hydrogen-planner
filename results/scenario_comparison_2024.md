# 2024 historical scenario comparison

- Input: all 8,784 real 2024 Duqm WEATHER_DATA capacity-factor records; no forecast values.
- Period: 01 Jan 2024 00:00 through 31 Dec 2024 23:00 NASA local solar time (LST).
- Scenarios use the same inputs as the seven-day comparison and each has 8,784 hourly steps.
- Current thresholds: r1_curtailment_pct=10, r2_unmet_kg=0, r3_min_utilization_pct=40, r4_storage_full_pct=20.
- KPI values are calculated with the current dispatch logic; recommendations use the current R1–R4 thresholds read at evaluation time.

| Scenario | Hours | PV capacity (MW) | Wind capacity (MW) | Electrolyzer capacity (MW) | Minimum load (%) | SEC (kWh/kg) | Storage capacity (kg) | Minimum storage (kg) | Initial storage (kg) | Daily demand (kg/day) | Total hydrogen (kg) | Electrolyzer utilization (%) | Unmet demand (kg) | Curtailed energy (MWh) | Curtailment share (%) | Storage full (%) | Recommendations triggered |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Base | 8784 | 100.00 | 100.00 | 50.00 | 10.00 | 52.00 | 20,000.00 | 2,000.00 | 10,000.00 | 8,000.00 | 2,935,270.806 | 34.753 | 0.000 | 242,513.627 | 61.373 | 66.280 | R1 (medium): Curtailment share is 61.4% (above threshold 10.0%). Increase electrolyzer or storage capacity.; R4 (medium): Storage-full hours is 66.3% (above threshold 20.0%). Increase storage capacity or hydrogen demand (offtake).; R3 (low): Electrolyzer utilization is 34.8% (below threshold 40.0%). Reduce electrolyzer capacity or add generation. |
| Small electrolyzer | 8784 | 100.00 | 100.00 | 25.00 | 10.00 | 52.00 | 20,000.00 | 2,000.00 | 10,000.00 | 8,000.00 | 2,829,363.640 | 66.998 | 97,638.804 | 248,020.799 | 62.767 | 44.262 | R2 (high): Unmet demand is 97,638.8 kg (above threshold 0.0 kg). Increase storage or production capacity.; R1 (medium): Curtailment share is 62.8% (above threshold 10.0%). Increase electrolyzer or storage capacity.; R4 (medium): Storage-full hours is 44.3% (above threshold 20.0%). Increase storage capacity or hydrogen demand (offtake). |
| Large storage | 8784 | 100.00 | 100.00 | 50.00 | 10.00 | 52.00 | 60,000.00 | 6,000.00 | 30,000.00 | 8,000.00 | 2,955,270.806 | 34.990 | 0.000 | 241,473.627 | 61.110 | 71.448 | R1 (medium): Curtailment share is 61.1% (above threshold 10.0%). Increase electrolyzer or storage capacity.; R4 (medium): Storage-full hours is 71.4% (above threshold 20.0%). Increase storage capacity or hydrogen demand (offtake).; R3 (low): Electrolyzer utilization is 35.0% (below threshold 40.0%). Reduce electrolyzer capacity or add generation. |

Storage minimum and initial levels are derived from the current configured percentages. No evaluation scenarios or runs were saved to the main database.
