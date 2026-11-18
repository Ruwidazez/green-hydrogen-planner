"""Application paths and approved default parameters."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("HYDROGEN_DB_PATH", str(ROOT / "data/app.db")))
MODEL_DIR = ROOT / "models"
LOG_DIR = ROOT / "logs"
SESSION_TIMEOUT_SECONDS = 30 * 60
LOCKOUT_MINUTES = 15
MAX_LOGIN_FAILURES = 5

# Values and units are kept together for seed metadata and future settings UI.
DEFAULT_PARAMETERS: dict[str, tuple[float, str]] = {
    "pv_performance_ratio": (0.80, "PV performance ratio (fraction)"),
    "pv_temp_coefficient": (-0.004, "PV temperature coefficient (1/°C)"),
    "pv_noct": (45, "Nominal operating cell temperature (°C)"),
    "wind_shear_exponent": (0.143, "Wind shear exponent"),
    "hub_height_m": (100, "Turbine hub height (m)"),
    "wind_cut_in": (3, "Wind cut-in speed (m/s)"),
    "wind_rated": (12, "Wind rated speed (m/s)"),
    "wind_cut_out": (25, "Wind cut-out speed (m/s)"),
    "sec_kwh_per_kg": (52, "Specific energy consumption (kWh/kg)"),
    "elz_min_load_pct": (10, "Electrolyzer minimum load (%)"),
    "storage_min_pct": (10, "Minimum storage (%)"),
    "storage_initial_pct": (50, "Initial storage (%)"),
    "default_pv_mw": (100, "Default PV capacity (MW)"),
    "default_wind_mw": (100, "Default wind capacity (MW)"),
    "default_elz_mw": (50, "Default electrolyzer capacity (MW)"),
    "default_storage_kg": (20000, "Default storage capacity (kg)"),
    "default_daily_demand_kg": (8000, "Default daily demand (kg/day)"),
    "r1_curtailment_pct": (10, "R1 curtailment threshold (%)"),
    "r2_unmet_kg": (0, "R2 unmet demand threshold (kg)"),
    "r3_min_utilization_pct": (40, "R3 minimum utilization (%)"),
    "r4_storage_full_pct": (20, "R4 storage full threshold (%)"),
}
