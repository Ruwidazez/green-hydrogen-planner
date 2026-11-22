"""TC22: read a genuine non-leap historical year; never create a year forecast.

Only source reads are allowed. Output is a console measurement; this is not the
Phase 6 evaluation/export pipeline.
"""
from pathlib import Path
import argparse
import sqlite3
import sys
from time import perf_counter

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import DB_PATH
from src.domain import Scenario
from src.simulation_engine import dispatch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DB_PATH)
    parser.add_argument("--year", type=int, default=2023)
    parser.add_argument("--location", type=int, default=1)
    args = parser.parse_args()
    with sqlite3.connect(f"{args.database.resolve().as_uri()}?mode=ro", uri=True) as connection:
        frame = pd.read_sql_query(
            """SELECT record_time,solar_cf,wind_cf FROM WEATHER_DATA
            WHERE location_id=? AND record_time>=? AND record_time<? ORDER BY record_time""",
            connection, params=(args.location, f"{args.year}-01-01", f"{args.year + 1}-01-01"))
    if len(frame) != 8760:
        raise ValueError(f"TC22 needs a complete non-leap real year (8,760 rows); found {len(frame):,}.")
    scenario = Scenario("Historical-year benchmark", 100., 100., 50., 10., 52.,
                        20000., 2000., 10000., 8000.)
    # All database reads completed before timing. Dispatch validates hourly spacing.
    elapsed = []
    for _ in range(10):
        start = perf_counter()
        result = dispatch(scenario, frame.record_time, frame.solar_cf.to_numpy(), frame.wind_cf.to_numpy())
        elapsed.append(perf_counter() - start)
    print(f"TC22: {len(frame):,} real WEATHER_DATA hours, {frame.record_time.iloc[0]} to "
          f"{frame.record_time.iloc[-1]} LST; 10 core runs; "
          f"mean {sum(elapsed)/len(elapsed):.6f} s; max {max(elapsed):.6f} s; "
          f"{'PASS' if max(elapsed) < 5 else 'FAIL'} (<5 s).")
    print(f"Calculated H2: {result['kpis']['total_h2_kg']:,.6f} kg. No database writes.")
    if max(elapsed) >= 5:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
