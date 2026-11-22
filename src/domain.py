"""Approved domain class contracts; processing arrives in later phases."""
from dataclasses import dataclass
from numbers import Real
import math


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
    """Immutable approved inputs, storing storage levels in kg, not percent."""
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

    def __post_init__(self) -> None:
        if not isinstance(self.scenario_name, str) or not self.scenario_name.strip():
            raise ValueError("Enter a scenario name.")
        values = [getattr(self, key) for key in self.__dataclass_fields__ if key != "scenario_name"]
        if any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v) for v in values):
            raise ValueError("Scenario inputs must be finite real numbers.")
        if min(self.pv_capacity_mw, self.wind_capacity_mw, self.electrolyzer_mw,
               self.kwh_per_kg, self.storage_capacity_kg) <= 0:
            raise ValueError("PV, wind, electrolyzer, storage capacities and SEC must be positive.")
        if not 0 <= self.min_load_pct <= 100 or self.daily_demand_kg < 0:
            raise ValueError("Minimum load must be 0–100%; daily demand must be nonnegative.")
        if not 0 <= self.min_storage_kg < self.initial_storage_kg <= self.storage_capacity_kg:
            raise ValueError("Storage must satisfy 0 ≤ minimum < initial ≤ capacity.")

    @classmethod
    def from_percentages(cls, *, min_storage_pct: float, initial_storage_pct: float, **kwargs) -> "Scenario":
        """Validate percentages before converting to the schema's kg fields."""
        for value in (min_storage_pct, initial_storage_pct):
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) \
                    or not 0 <= value <= 100:
                raise ValueError("Storage percentages must be finite numbers from 0 to 100.")
        capacity = kwargs["storage_capacity_kg"]
        if isinstance(capacity, bool) or not isinstance(capacity, Real) or not math.isfinite(capacity):
            raise ValueError("Storage capacity must be a finite real number.")
        return cls(**kwargs, min_storage_kg=capacity * (min_storage_pct / 100),
                   initial_storage_kg=capacity * (initial_storage_pct / 100))


@dataclass(frozen=True)
class SimulationResult:
    """Summary output contract; no fabricated result defaults."""
    total_h2_kg: float
    utilization_pct: float
    unmet_demand_kg: float
    curtailed_mwh: float
    storage_full_pct: float
