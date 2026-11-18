"""Approved domain class contracts; processing arrives in later phases."""
from dataclasses import dataclass


@dataclass(frozen=True)
class WeatherRecord:
    """An hourly NASA LST observation and derived capacity factors."""
    record_time: str
    solar_irradiance: float
    wind_speed: float
    temperature: float
    humidity: float
    solar_cf: float
    wind_cf: float


@dataclass(frozen=True)
class Forecast:
    """One predicted hour, retaining the approved database units."""
    forecast_time: str
    solar_cf: float
    wind_cf: float
    available_mw: float
    h2_kg: float


@dataclass(frozen=True)
class Scenario:
    """Plant and storage inputs; validation is implemented in Phase 4."""
    scenario_name: str
    pv_capacity_mw: float
    wind_capacity_mw: float
    electrolyzer_mw: float
    min_load_pct: float
    kwh_per_kg: float
    storage_capacity_kg: float
    min_storage_kg: float
    initial_storage_kg: float
    daily_demand_kg: float


@dataclass(frozen=True)
class SimulationResult:
    """Summary output contract; no fabricated result defaults."""
    total_h2_kg: float
    utilization_pct: float
    unmet_demand_kg: float
    curtailed_mwh: float
    storage_full_pct: float
