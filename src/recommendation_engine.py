"""Strict, configurable R1–R4 rules; historical messages are never regenerated."""
from __future__ import annotations
import math

WITHIN_THRESHOLDS = "The scenario operates within all configured thresholds."
THRESHOLD_KEYS = ("r1_curtailment_pct", "r2_unmet_kg", "r3_min_utilization_pct", "r4_storage_full_pct")


class RecommendationEngine:
    """Evaluate current validated thresholds once per new simulation."""

    @staticmethod
    def evaluate(kpis: dict, thresholds: dict) -> list[dict]:
        for key in THRESHOLD_KEYS:
            value = thresholds.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) or value < 0 \
                    or (key != "r2_unmet_kg" and value > 100):
                raise ValueError(f"Invalid stored recommendation threshold: {key}")
        rules = (
            ("R2", "high", "unmet_demand_kg", "r2_unmet_kg", "kg", "Unmet demand",
             "Increase storage or production capacity.", False),
            ("R1", "medium", "curtailment_pct", "r1_curtailment_pct", "%", "Curtailment share",
             "Increase electrolyzer or storage capacity.", False),
            ("R4", "medium", "storage_full_pct", "r4_storage_full_pct", "%", "Storage-full hours",
             "Increase storage capacity or hydrogen demand (offtake).", False),
            ("R3", "low", "utilization_pct", "r3_min_utilization_pct", "%", "Electrolyzer utilization",
             "Reduce electrolyzer capacity or add generation.", True),
        )
        result = []
        for code, priority, key, threshold_key, unit, label, advice, below in rules:
            value, threshold = kpis[key], thresholds[threshold_key]
            if not math.isfinite(value):
                raise ValueError("Recommendation KPIs must be finite.")
            if (value < threshold) if below else (value > threshold):
                # Percentages use one decimal and kg values use readable grouping.
                # Keep a thin space before units other than percent.
                value_text = f"{value:,.1f}%" if unit == "%" else f"{value:,.1f} {unit}"
                threshold_text = f"{threshold:,.1f}%" if unit == "%" else f"{threshold:,.1f} {unit}"
                result.append(dict(category=code, priority=priority,
                                   message=f"{label} is {value_text} "
                                   f"({'below' if below else 'above'} threshold {threshold_text}). {advice}"))
        return result
