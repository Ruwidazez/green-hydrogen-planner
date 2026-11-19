"""Staged CSV validation, chronological hourly cleaning and atomic persistence."""
from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import datetime

import numpy as np
import pandas as pd

from src.domain import WeatherRecord
from src.energy_calculator import EnergyCalculator

WEATHER_COLUMNS = ["solar_irradiance", "wind_speed", "temperature", "humidity"]
NASA_COLUMNS = dict(zip(["ALLSKY_SFC_SW_DWN", "WS50M", "T2M", "RH2M"], WEATHER_COLUMNS))
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class DataManager:
    """No writes during preview; commit revalidates exact bytes and location."""

    def __init__(self, database) -> None:
        self.database = database

    @staticmethod
    def upload_key(content: bytes, location_id: int) -> str:
        """Bind consent and completed-upload state to both file bytes and site."""
        return hashlib.sha256(str(location_id).encode() + b"\0" + content).hexdigest()

    @staticmethod
    def parse(content: bytes, filename: str) -> pd.DataFrame:
        """Parse strict NASA-header or generic CSV, without silently coercing errors."""
        if not filename.lower().endswith(".csv"):
            raise ValueError("Choose a .csv file.")
        if len(content) > MAX_UPLOAD_BYTES:
            raise ValueError("The CSV exceeds the 20 MB upload limit.")
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV must be UTF-8 encoded text.") from exc
        if "\0" in text:
            raise ValueError("The file contains binary content, not CSV text.")
        lines = text.splitlines()
        if "-END HEADER-" in [line.strip() for line in lines]:
            end = next(i for i, line in enumerate(lines) if line.strip() == "-END HEADER-")
            header = "\n".join(lines[:end]).upper()
            if "UTC" in header and "LST" not in header:
                raise ValueError("NASA timestamps must use LST. Download with time-standard=LST.")
            text = "\n".join(lines[end + 1:])
        try:
            rows = list(csv.reader(io.StringIO(text), strict=True))
            rows = [row for row in rows if row]  # allow empty lines, not empty observations
            if len(rows) < 2:
                raise ValueError("CSV must contain a header and at least one observation.")
            columns = [column.strip() for column in rows[0]]
            if len(set(columns)) != len(columns):
                raise ValueError("CSV has duplicate column names.")
            if any(len(row) != len(columns) for row in rows[1:]):
                raise ValueError("Malformed CSV: each row must have the same number of fields as the header.")
            frame = pd.DataFrame(rows[1:], columns=columns)
        except csv.Error as exc:
            raise ValueError("Malformed CSV quoting or fields.") from exc
        nasa = all(column in frame for column in ["YEAR", "MO", "DY", "HR"])
        required = list(NASA_COLUMNS) if nasa else ["time", *WEATHER_COLUMNS]
        missing = [column for column in required if column not in frame]
        if missing:
            raise ValueError("Missing required columns: " + ", ".join(missing))
        try:
            if nasa:
                parts = frame[["YEAR", "MO", "DY", "HR"]]
                if not parts.map(lambda value: bool(re.fullmatch(r"\d{1,4}", value.strip()))).all().all():
                    raise ValueError()
                dates = [datetime(*(int(value) for value in row)) for row in parts.itertuples(index=False, name=None)]
            else:
                pattern = r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?"
                if not frame["time"].map(lambda value: bool(re.fullmatch(pattern, value.strip()))).all():
                    raise ValueError()
                dates = [datetime.fromisoformat(value.strip()) for value in frame["time"]]
            if any(date.minute or date.second or date.microsecond for date in dates):
                raise ValueError()
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("Invalid timestamp: use valid hourly dates in LST, without timezone offsets.") from exc
        frame = frame.rename(columns=NASA_COLUMNS)
        output = pd.DataFrame({"record_time": pd.DatetimeIndex(dates)})
        for column in WEATHER_COLUMNS:
            values = frame[column].str.strip()
            absent = values.str.lower().isin(["", "nan", "na", "null", "none", "n/a"])
            try:
                numeric = pd.to_numeric(values.mask(absent), errors="raise").astype(float)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid number in {column}; use numeric values or empty missing cells.") from exc
            numeric = numeric.mask(numeric == -999)
            if np.isinf(numeric).any():
                raise ValueError(f"Non-finite number in {column}.")
            output[column] = numeric
        DataManager.validate_observations(output)
        return output

    @staticmethod
    def validate_observations(frame: pd.DataFrame) -> None:
        """NASA fill and missing values are excluded, never classified as range errors."""
        for column, lower, upper in [
            ("solar_irradiance", 0, 1400), ("wind_speed", 0, 40), ("humidity", 0, 100),
        ]:
            values = frame[column].dropna()
            if not values.between(lower, upper).all():
                raise ValueError(f"{column} must be between {lower} and {upper}; no data was written.")

    @staticmethod
    def clean(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
        """Interpolate whole bounded missing runs ≤3 elapsed hours, never a prefix."""
        unique = frame.drop_duplicates("record_time", keep="first").sort_values("record_time")
        span = int((unique.record_time.iloc[-1] - unique.record_time.iloc[0]).total_seconds() / 3600) + 1
        # A tiny malicious file must not expand into an unbounded hourly allocation.
        if span > 24 * 366 * 100:
            raise ValueError("Date coverage exceeds 100 years. Split the CSV into shorter periods.")
        grid = unique.set_index("record_time").reindex(
            pd.date_range(unique.record_time.iloc[0], unique.record_time.iloc[-1], freq="h", name="record_time"))
        missing_pct = (grid[WEATHER_COLUMNS].isna().mean() * 100).to_dict()
        missing_before = int(grid[WEATHER_COLUMNS].isna().sum().sum())
        for column in WEATHER_COLUMNS:
            absent = grid[column].isna()
            groups = absent.ne(absent.shift()).cumsum()
            lengths = absent.groupby(groups).transform("sum")
            bounded = grid[column].ffill().notna() & grid[column].bfill().notna()
            eligible = absent & lengths.le(3) & bounded
            interpolated = grid[column].interpolate(method="time", limit_area="inside")
            grid.loc[eligible, column] = interpolated.loc[eligible]
        unresolved = grid[WEATHER_COLUMNS].isna().any(axis=1)
        cleaned = grid.loc[~unresolved].reset_index()
        stats = {
            "input_rows": len(frame), "duplicates_removed": len(frame) - len(unique),
            "unique_rows": len(unique), "hourly_rows": len(grid), "missing_hours_added": len(grid) - len(unique),
            "missing_percent": missing_pct, "filled_cells": missing_before - int(grid[WEATHER_COLUMNS].isna().sum().sum()),
            "dropped_hours": int(unresolved.sum()), "cleaned_rows": len(cleaned),
            "source_start": unique.record_time.iloc[0], "source_end": unique.record_time.iloc[-1],
        }
        return cleaned, stats

    def preview(self, content: bytes, filename: str, location_id: int) -> dict:
        """Assess missingness on the deduplicated elapsed-hour grid and calculate CFs."""
        if not self.database.query("SELECT 1 FROM LOCATION WHERE location_id = ?", (location_id,)):
            raise ValueError("Select an existing stored location.")
        frame = self.parse(content, filename)
        cleaned, stats = self.clean(frame)
        if cleaned.empty:
            raise ValueError("No complete valid observations remain after cleaning. Upload another dataset.")
        calculator = EnergyCalculator.from_database(self.database)
        cleaned["solar_cf"] = calculator.solar_capacity_factor(cleaned.solar_irradiance.to_numpy(), cleaned.temperature.to_numpy())
        cleaned["wind_cf"] = calculator.wind_capacity_factor(calculator.hub_height_wind(cleaned.wind_speed.to_numpy()))
        cleaned["record_time"] = cleaned.record_time.dt.strftime("%Y-%m-%dT%H:%M:%S")
        return {
            "key": self.upload_key(content, location_id), "data": cleaned, "stats": stats,
            "requires_confirmation": any(value > 20 for value in stats["missing_percent"].values()),
            "means": cleaned[WEATHER_COLUMNS].mean().to_dict(),
        }

    def commit(self, content: bytes, filename: str, location_id: int, confirmation_key: str | None = None) -> dict:
        """Rebuild from original bytes/current settings before one transaction."""
        preview = self.preview(content, filename, location_id)
        if preview["requires_confirmation"] and confirmation_key != preview["key"]:
            raise ValueError("More than 20% is missing. Confirm this exact upload and location before importing.")
        records = (WeatherRecord(*row) for row in preview["data"].itertuples(index=False, name=None))
        inserted, skipped = self.database.insert_weather(location_id, records)
        return {"inserted": inserted, "skipped": skipped, "cleaned_rows": len(preview["data"])}
