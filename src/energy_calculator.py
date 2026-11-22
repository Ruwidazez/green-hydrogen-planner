"""Pure vectorized weather-to-capacity-factor equations 4.1–4.4."""
from __future__ import annotations

from collections.abc import Mapping
import numpy as np


class EnergyCalculator:
    """Validate a parameter set once; calculations never read or write storage."""

    PARAMETER_KEYS = (
        "pv_performance_ratio", "pv_temp_coefficient", "pv_noct",
        "wind_shear_exponent", "hub_height_m", "wind_cut_in", "wind_rated", "wind_cut_out",
    )

    def __init__(self, parameters: Mapping[str, float]) -> None:
        self.parameters = {key: float(parameters[key]) for key in self.PARAMETER_KEYS}
        p = self.parameters
        if not all(np.isfinite(list(p.values()))):
            raise ValueError("Calculation parameters must be finite.")
        if not 0 < p["pv_performance_ratio"] <= 1:
            raise ValueError("PV performance ratio must be greater than zero and at most one.")
        if p["pv_temp_coefficient"] > 0 or p["pv_noct"] <= 20:
            raise ValueError("PV coefficient must be non-positive and NOCT must exceed 20 °C.")
        if p["hub_height_m"] <= 0 or not 0 <= p["wind_shear_exponent"] <= 1:
            raise ValueError("Hub height must be positive; wind shear exponent must be in [0, 1].")
        if not 0 <= p["wind_cut_in"] < p["wind_rated"] < p["wind_cut_out"]:
            raise ValueError("Wind speeds must satisfy 0 ≤ cut-in < rated < cut-out.")

    @classmethod
    def from_database(cls, database) -> "EnergyCalculator":
        """Load current stored settings at the service boundary, in one read."""
        rows = database.query("SELECT param_key, param_value FROM SYSTEM_PARAMETER")
        return cls({row["param_key"]: row["param_value"] for row in rows})

    @staticmethod
    def _values(values, *, nonnegative: bool = False) -> np.ndarray:
        raw = np.asarray(values)
        if raw.dtype.kind not in "iuf":
            raise ValueError("Calculation inputs must be real numbers, not booleans or text.")
        result = raw.astype(float)
        if not np.isfinite(result).all() or (nonnegative and (result < 0).any()):
            raise ValueError("Calculation inputs must be finite and speeds/irradiance non-negative.")
        return result

    def hub_height_wind(self, wind_speed) -> np.ndarray:
        """Equation 4.1: extrapolate NASA wind at 50 m to the stored hub height."""
        p = self.parameters
        return self._values(wind_speed, nonnegative=True) * (p["hub_height_m"] / 50) ** p["wind_shear_exponent"]

    def cell_temperature(self, irradiance, air_temperature) -> np.ndarray:
        """Equation 4.2: irradiance in W/m²; temperatures in °C."""
        g = self._values(irradiance, nonnegative=True)
        air = self._values(air_temperature)
        try:
            return air + g * (self.parameters["pv_noct"] - 20) / 800
        except ValueError as exc:
            raise ValueError("Irradiance and temperature shapes must be compatible.") from exc

    def solar_capacity_factor(self, irradiance, air_temperature) -> np.ndarray:
        """Equation 4.3 with the approved lower AND upper clipping bounds."""
        p = self.parameters
        g = self._values(irradiance, nonnegative=True)
        cell = self.cell_temperature(g, air_temperature)
        return np.clip(g / 1000 * p["pv_performance_ratio"] *
                       (1 + p["pv_temp_coefficient"] * (cell - 25)), 0, 1)

    def wind_capacity_factor(self, hub_wind) -> np.ndarray:
        """Equation 4.4: cut-in inclusive, rated inclusive, cut-out exclusive."""
        v = self._values(hub_wind, nonnegative=True)
        p = self.parameters
        ci, rated, co = p["wind_cut_in"], p["wind_rated"], p["wind_cut_out"]
        return np.where((v >= ci) & (v < rated), (v ** 3 - ci ** 3) / (rated ** 3 - ci ** 3),
                        np.where((v >= rated) & (v < co), 1.0, 0.0))

    @staticmethod
    def available_power(solar_cf, wind_cf, pv_mw: float, wind_mw: float) -> np.ndarray:
        """Equation 4.5: capacity factors times installed MW, without storage."""
        capacities = np.asarray([pv_mw, wind_mw], dtype=float)
        if not np.isfinite(capacities).all() or (capacities <= 0).any():
            raise ValueError("PV and wind capacities must be positive finite numbers.")
        solar = EnergyCalculator._values(solar_cf, nonnegative=True)
        wind = EnergyCalculator._values(wind_cf, nonnegative=True)
        if solar.shape != wind.shape or (solar > 1).any() or (wind > 1).any():
            raise ValueError("Capacity factors must have matching shapes and lie in [0, 1].")
        return solar * pv_mw + wind * wind_mw
