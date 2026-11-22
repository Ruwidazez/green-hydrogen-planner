"""Presentation-only formatting; never changes stored observations or controls."""
from __future__ import annotations

from numbers import Real
import math
import numpy as np
import pandas as pd
from datetime import datetime


def friendly_datetime(value: object, basis: str | None = None) -> str:
    """Format display dates only; retain canonical timestamps in storage/exports."""
    if value is None or pd.isna(value):
        return "—"
    try:
        timestamp = pd.Timestamp(value)
        if timestamp.tzinfo is not None:
            timestamp = timestamp.tz_convert("UTC")
        label = basis or ("UTC" if timestamp.tzinfo is not None else "LST")
        return timestamp.strftime("%d %b %Y, %H:%M") + f" {label}"
    except (ValueError, TypeError):
        return display_value(value)


def display_value(value: object, decimals: int | None = None) -> str:
    """Render absent/non-finite/boolean analytics as a dash, preserving zero."""
    if isinstance(value, (bool, np.bool_)) or value is None:
        return "—"
    if isinstance(value, (datetime, pd.Timestamp)):
        return friendly_datetime(value)
    if isinstance(value, str):
        if len(value) >= 19 and value[4:5] == "-" and value[10:11] == "T":
            try:
                timestamp = datetime.fromisoformat(value)
                return friendly_datetime(timestamp, "UTC" if timestamp.tzinfo else "LST")
            except ValueError:
                pass
        return "—" if value.strip().lower() in {"none", "nan", "nat", "true", "false", "<na>", ""} else value
    if pd.isna(value):
        return "—"
    if isinstance(value, Real):
        if not math.isfinite(value):
            return "—"
        places = decimals if decimals is not None else (0 if float(value).is_integer() else 2)
        return f"{value:,.{places}f}"
    return str(value)


def display_table(frame: pd.DataFrame, decimals: int = 2) -> pd.DataFrame:
    """Return a display copy, leaving the service frame numeric and unchanged."""
    return frame.map(lambda value: display_value(value, decimals if isinstance(value, Real) else None))
