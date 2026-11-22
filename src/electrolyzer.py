"""Pure vectorized forecast conversion, equations 4.6–4.7 (UC06)."""
import numpy as np
from src.energy_calculator import EnergyCalculator


class Electrolyzer:
    """Convert available power without Phase 4 storage or demand dispatch."""

    @staticmethod
    def production(solar_cf, wind_cf, pv_mw: float, wind_mw: float,
                   elz_mw: float, min_load_pct: float, sec: float) -> tuple:
        """Return available MW, used MW and hourly kg at a fixed one-hour step."""
        parameters = np.asarray([elz_mw, min_load_pct, sec], dtype=float)
        if not np.isfinite(parameters).all() or min(elz_mw, sec) <= 0 \
                or not 0 <= min_load_pct <= 100:
            raise ValueError("Electrolyzer capacity and SEC must be positive; minimum load must be 0–100%.")
        available = EnergyCalculator.available_power(solar_cf, wind_cf, pv_mw, wind_mw)
        used = np.where(available >= elz_mw * min_load_pct / 100, np.minimum(available, elz_mw), 0)
        return available, used, used * 1000 / sec
