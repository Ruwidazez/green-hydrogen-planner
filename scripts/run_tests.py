"""Run automated Chapter 4 test cases TC01–TC23 and write report files."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "results"
CSV_PATH = OUTPUT_DIR / "test_results.csv"
MARKDOWN_PATH = OUTPUT_DIR / "test_results.md"
TESTED_BY = "Rawida (automated run)"
REPORT_COLUMNS = (
    "ID", "Type", "Test case", "Input", "Expected result", "Actual result",
    "Status", "Time (ms)", "Date", "Tested by",
)
ALLOWED_TYPES = {"Unit", "Integration", "System", "User Acceptance"}


@dataclass(frozen=True)
class Case:
    case_id: str
    test_type: str
    test_case: str
    input_condition: str
    expected: str
    test_patterns: tuple[str, ...]


CASES = (
    Case("TC01", "System", "Login with valid account", "Correct username and password",
         "Access granted with the correct role.", ("test_tc01_valid_login",)),
    Case("TC02", "System", "Login with invalid account", "Wrong password",
         "Access denied with an error message.",
         ("test_tc02_invalid_login", "test_tc02_login_component_and_generic_error")),
    Case("TC03", "Integration", "Import valid dataset", "CSV with all required columns",
         "Records stored and summary displayed.",
         ("test_tc03_preview_commit_and_duplicate_reimport", "test_tc03_tc15_import_preview_consent_commit_and_rerun")),
    Case("TC04", "Integration", "Import invalid dataset", "CSV with a missing column or malformed content",
         "File rejected with an error message.",
         ("test_tc04_invalid_inputs_do_not_write", "test_tc04_import_invalid_file_has_feedback_and_no_write")),
    Case("TC05", "Integration", "Preprocess missing values", "Dataset with bounded missing values",
         "Missing values handled; no empty values remain.", ("test_tc05_whole_bounded_gaps",)),
    Case("TC06", "Integration", "Train forecasting model", "17,544 real NASA hourly records for Duqm",
         "Models saved; MAE, RMSE and R² measured and displayed.",
         ("test_tc06_train_models_on_real_duqm_data", "test_tc06_tc07_training_forecast_pages_and_backup")),
    Case("TC07", "Integration", "Generate forecast", "Horizon of 7 days using trained models",
         "Forecast chart and table displayed and stored.",
         ("test_tc07_generate_seven_day_forecast_from_real_models", "test_tc06_tc07_training_forecast_pages_and_backup")),
    Case("TC08", "Unit", "Invalid scenario parameters", "Electrolyzer capacity of zero or negative",
         "Validation error; simulation does not run.", ("test_tc08_tc09_form_save_run_and_reruns", "test_tc08_finite_validation")),
    Case("TC09", "System", "Run simulation", "Valid saved scenario and forecast",
         "Results stored; storage stays between its minimum and capacity.", ("test_tc08_tc09_form_save_run_and_reruns", "test_tc09_hourly_conservation")),
    Case("TC10", "User Acceptance", "Compare scenarios", "Two saved simulation runs",
         "Comparison chart and table displayed.", ("test_tc10_compare_has_unit_separated_figures",)),
    Case("TC11", "Unit", "Generate recommendations", "Run with curtailment above the R1 threshold",
         "Recommendation R1 displayed with a priority.", ("test_tc11_rule_boundaries_priority_and_correct_r4",)),
    Case("TC12", "User Acceptance", "Export report", "Completed simulation run",
         "Report file downloaded with results and recommendations.", ("test_tc12_",)),
    Case("TC13", "System", "Restricted function", "Viewer tries to import a dataset",
         "Access denied.", ("test_tc13_direct_page_component_denies_viewer",)),
    Case("TC14", "Integration", "Import raw NASA POWER file", "Unedited NASA CSV with text header",
         "Header skipped, columns mapped, records stored.", ("test_tc14_raw_nasa_header",)),
    Case("TC15", "Integration", "Dataset with many gaps", "More than 20% missing values",
         "Warning shown; import continues only after confirmation.",
         ("test_tc15_missing_sentinel_confirmation_bound_to_bytes_and_location",
          "test_tc03_tc15_import_preview_consent_commit_and_rerun")),
    Case("TC16", "Unit", "Hydrogen calculation", "52 MWh to electrolyzer; SEC = 52 kWh/kg",
         "Exactly 1,000 kg of hydrogen produced.", ("test_tc16_hydrogen_calculation",)),
    Case("TC17", "Unit", "Electrolyzer minimum load", "Available power below 10% of rated capacity",
         "No hydrogen produced; energy counted as curtailed.", ("test_tc17_electrolyzer_minimum_load",)),
    Case("TC18", "Unit", "Forecast horizon limits", "Horizon of 0 and 8 days",
         "Validation message; no forecast stored.", ("test_tc18_invalid_horizons_rejected_without_writes",)),
    Case("TC19", "System", "Model acceptance", "Real Duqm dataset with chronological test set",
         "RF RMSE lower than baseline for both targets; solar R² ≥ 0.70.", ("test_tc19_real_model_acceptance_reports_measured_targets",)),
    Case("TC20", "Integration", "Configure rule threshold", "Administrator sets R1 threshold to 5%",
         "New threshold used in next run; change stored with user and time.", ("test_tc20_updated_r1_threshold_applies_to_next_run_and_is_audited",)),
    Case("TC21", "User Acceptance", "View history", "Planner opens the history page",
         "Saved forecasts and runs listed, newest first.",
         ("test_tc21_planner_history_page_lists_newest_first",
          "test_tc21_viewer_inline_history_filters_and_no_mutating_actions")),
    Case("TC22", "System", "Simulation performance", "One real historical year (8,760 hourly steps)",
         "Simulation completes in under 5 seconds.", ("test_tc22_one_year_real_data_completes_under_five_seconds",)),
    Case("TC23", "System", "Account lockout", "Five consecutive wrong passwords",
         "Account locked for 15 minutes.", ("test_tc23_lockout_and_recovery",)),
)

CASE_SELECTION = " or ".join(case.case_id.lower() for case in CASES)


def _test_records(xml_path: Path) -> list[dict]:
    root = ET.parse(xml_path).getroot()
    records = []
    for testcase in root.findall(".//testcase"):
        properties = {
            prop.get("name", ""): prop.get("value", "")
            for prop in testcase.findall("./properties/property")
        }
        failure = testcase.find("./failure")
        error = testcase.find("./error")
        skipped = testcase.find("./skipped")
        outcome = "failed" if failure is not None or error is not None else (
            "skipped" if skipped is not None else "passed"
        )
        records.append({
            "name": testcase.get("name", ""),
            "classname": testcase.get("classname", ""),
            "duration": float(testcase.get("time", "0") or 0),
            "properties": properties,
            "outcome": outcome,
            "failure_text": (
                (failure if failure is not None else error).get("message", "")
                if failure is not None or error is not None else ""
            ),
        })
    return records


def _matches(record: dict, case: Case) -> bool:
    full_name = f"{record['classname']}::{record['name']}"
    return any(pattern in full_name for pattern in case.test_patterns)


def _case_result(case: Case, records: list[dict], run_date: str) -> dict:
    matching = [record for record in records if _matches(record, case)]
    property_name = f"{case.case_id}_actual"
    actual_parts = []
    actual_records = []
    for record in matching:
        value = record["properties"].get(property_name, "").strip()
        if value:
            actual_records.append(record)
            if value not in actual_parts:
                actual_parts.append(value)

    if not matching:
        actual = "No matching automated pytest test was collected."
        status = "FAIL"
        duration = 0.0
    elif not actual_parts:
        failed = next((r for r in matching if r["outcome"] != "passed"), None)
        actual = (
            f"Pytest failed before recording an actual result: {failed['failure_text']}"
            if failed else "Pytest passed but did not record the measured actual result."
        )
        status = "FAIL"
        duration = sum(record["duration"] for record in matching) * 1000
    else:
        pytest_failed = any(record["outcome"] != "passed" for record in matching)
        actual = " ".join(actual_parts)
        status = "FAIL" if pytest_failed else "PASS"
        duration = sum(record["duration"] for record in (actual_records or matching)) * 1000
        if case.case_id == "TC19":
            acceptance = next(
                (record["properties"].get("TC19_status", "").upper()
                 for record in actual_records if record["properties"].get("TC19_status")),
                "",
            )
            if acceptance in {"PASS", "FAIL"}:
                status = "FAIL" if pytest_failed or acceptance == "FAIL" else "PASS"

    return {
        "ID": case.case_id,
        "Type": case.test_type,
        "Test case": case.test_case,
        "Input": case.input_condition,
        "Expected result": case.expected,
        "Actual result": actual,
        "Status": status,
        "Time (ms)": f"{duration:.2f}",
        "Date": run_date,
        "Tested by": TESTED_BY,
    }


def _write_csv(rows: list[dict]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=REPORT_COLUMNS, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def _markdown_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _write_markdown(rows: list[dict]) -> None:
    passed = sum(row["Status"] == "PASS" for row in rows)
    failed = sum(row["Status"] == "FAIL" for row in rows)
    lines = [
        "# Chapter 5 — Automated test results",
        "",
        f"**Summary:** {len(rows)} total test cases, {passed} passed, {failed} failed.",
        "",
        "## Results by test level",
        "",
        "| Type | Total | Passed | Failed |",
        "|---|---:|---:|---:|",
    ]
    for test_type in ("Unit", "Integration", "System", "User Acceptance"):
        group = [row for row in rows if row["Type"] == test_type]
        lines.append(
            f"| {test_type} | {len(group)} | "
            f"{sum(row['Status'] == 'PASS' for row in group)} | "
            f"{sum(row['Status'] == 'FAIL' for row in group)} |"
        )
    lines.extend(("", "## Test case details", "", "| " + " | ".join(REPORT_COLUMNS) + " |",
                  "| " + " | ".join("---" for _ in REPORT_COLUMNS) + " |"))
    for row in rows:
        lines.append("| " + " | ".join(_markdown_cell(row[column]) for column in REPORT_COLUMNS) + " |")
    lines.append("")
    MARKDOWN_PATH.write_text("\n".join(lines), encoding="utf-8")


def _print_summary(rows: list[dict], pytest_exit: int, pytest_tests: int) -> None:
    passed = sum(row["Status"] == "PASS" for row in rows)
    failed = sum(row["Status"] == "FAIL" for row in rows)
    print(f"\nTC01–TC23 summary: {len(rows)} total, {passed} passed, {failed} failed.")
    print(f"Selected pytest cases: {pytest_tests}; pytest process exit code: {pytest_exit}.")
    for row in rows:
        print(f"{row['ID']} {row['Status']}: {row['Actual result']}")
    print("\nBreakdown by Type:")
    for test_type in ("Unit", "Integration", "System", "User Acceptance"):
        group = [row for row in rows if row["Type"] == test_type]
        print(f"  {test_type}: {len(group)} total, "
              f"{sum(row['Status'] == 'PASS' for row in group)} passed, "
              f"{sum(row['Status'] == 'FAIL' for row in group)} failed")
    print(f"\nWrote {CSV_PATH.relative_to(ROOT)} and {MARKDOWN_PATH.relative_to(ROOT)}.")


def main() -> int:
    if len({case.case_id for case in CASES}) != 23:
        raise RuntimeError("The test manifest must contain exactly TC01–TC23.")
    if any(case.test_type not in ALLOWED_TYPES for case in CASES):
        raise RuntimeError("Every test case must use one of the four approved test levels.")

    date = datetime.now(ZoneInfo("Asia/Muscat")).date().isoformat()
    with tempfile.TemporaryDirectory(prefix="tc-results-") as temporary:
        junit_path = Path(temporary) / "results.xml"
        command = [
            sys.executable, "-m", "pytest", "-q", "-k", CASE_SELECTION,
            "-o", "junit_family=xunit1", "--junitxml", str(junit_path),
        ]
        completed = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.stderr:
            print(completed.stderr, file=sys.stderr, end="")
        records = _test_records(junit_path) if junit_path.exists() else []

    rows = [_case_result(case, records, date) for case in CASES]
    _write_csv(rows)
    _write_markdown(rows)
    _print_summary(rows, completed.returncode, len(records))
    return 1 if completed.returncode or any(row["Status"] == "FAIL" for row in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
