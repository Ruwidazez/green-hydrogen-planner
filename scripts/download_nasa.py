"""Download genuine annual NASA POWER CSV responses and join their data rows."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import ROOT
from src.data_manager import DataManager

ENDPOINT = "https://power.larc.nasa.gov/api/temporal/hourly/point"
FIELDS = "ALLSKY_SFC_SW_DWN,WS50M,T2M,RH2M"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024


def annual_url(latitude: float, longitude: float, year: int) -> str:
    """Construct the prescribed RE/LST hourly endpoint with all four fields."""
    return ENDPOINT + "?" + urlencode({
        "parameters": FIELDS, "community": "RE", "longitude": longitude,
        "latitude": latitude, "start": f"{year}0101", "end": f"{year}1231",
        "format": "CSV", "time-standard": "LST",
    }, safe=",")


def download(latitude: float = 19.66, longitude: float = 57.70,
             start_year: int = 2023, end_year: int = 2024,
             output_dir: Path = ROOT / "data/sample", opener=urlopen) -> Path:
    """Request each year once, preserve bytes and combine without NASA preambles.

    No retries or substitute data. A failed request leaves any successful raw
    responses intact, but never publishes a partial combined dataset.
    """
    if not math.isfinite(latitude) or not -90 <= latitude <= 90 \
            or not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("Coordinates must be finite: latitude −90…90, longitude −180…180.")
    if not isinstance(start_year, int) or not isinstance(end_year, int) \
            or not 1984 <= start_year <= end_year < datetime.now(timezone.utc).year:
        raise ValueError("Use complete years from 1984 through last year, with start ≤ end.")
    if end_year - start_year >= 40:
        raise ValueError("Download at most 40 years per invocation.")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = f"nasa_power_{latitude:.4f}_{longitude:.4f}"
    combined = io.StringIO()
    common_header = None
    provenance = []
    for year in range(start_year, end_year + 1):
        url = annual_url(latitude, longitude, year)
        try:
            with opener(Request(url, headers={"User-Agent": "GreenHydrogenPlanner/2.0"}), timeout=90) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            raise RuntimeError(f"NASA POWER returned HTTP {exc.code} for {year}. "
                               "Check service availability and coordinates, then rerun the command.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Could not reach NASA POWER for {year}. Check network access and rerun; "
                               "no replacement data was generated.") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise RuntimeError(f"NASA response for {year} exceeded 10 MB; no combined file was created.")
        # Save first: the original response bytes are a provenance artifact even
        # if validation later reports a service message rather than weather CSV.
        raw_path = output_dir / f"{prefix}_{year}_raw.csv"
        raw_path.write_bytes(raw)
        try:
            DataManager.parse(raw, raw_path.name)
            text = raw.decode("utf-8-sig")
            lines = text.splitlines()
            end = next(index for index, line in enumerate(lines) if line.strip() == "-END HEADER-")
            data_lines = [line for line in lines[end + 1:] if line.strip()]
            header = data_lines[0]
            if common_header is not None and header != common_header:
                raise ValueError("Annual CSV column headers differ.")
            if common_header is None:
                combined.write(header + "\n")
                common_header = header
            combined.write("\n".join(data_lines[1:]) + "\n")
        except (ValueError, UnicodeDecodeError, StopIteration, IndexError) as exc:
            raise RuntimeError(f"NASA returned invalid weather CSV for {year}. Raw response was preserved "
                               f"at {raw_path}; check the response/service before retrying.") from exc
        provenance.append({"year": year, "url": url, "raw_file": raw_path.name,
                           "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)})
        print(f"Saved unchanged NASA response for {year}: {raw_path}")
    output = output_dir / f"{prefix}_{start_year}-{end_year}_combined.csv"
    output.write_text(combined.getvalue(), encoding="utf-8")
    output.with_suffix(".provenance.json").write_text(json.dumps({
        "source": "NASA POWER", "time_standard": "LST",
        "downloaded_at": datetime.now(timezone.utc).isoformat(), "responses": provenance,
    }, indent=2), encoding="utf-8")
    return output


def main() -> int:
    """CLI with actionable errors and nonzero exit status on failure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latitude", "--lat", type=float, default=19.66)
    parser.add_argument("--longitude", "--lon", type=float, default=57.70)
    parser.add_argument("--start-year", type=int, default=2023)
    parser.add_argument("--end-year", type=int, default=2024)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/sample")
    args = parser.parse_args()
    try:
        output = download(args.latitude, args.longitude, args.start_year, args.end_year, args.output_dir)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        return 1
    print(f"Import-ready combined CSV: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
