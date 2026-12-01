"""System Settings presentation for administrators."""
from __future__ import annotations

import html
import logging

import pandas as pd
import streamlit as st

from src.auth import User
from src.db import DatabaseManager
from src.settings_service import (
    DEFAULT_PARAMETERS,
    PARAMETER_LIMITS,
    PARAMETER_UNITS,
    SettingsService,
)
from src.ui.formatting import friendly_datetime
from src.ui.theme import page_header

_LOG = logging.getLogger("hydrogen.ui")
_ARABIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)
_PARAMETER_WIDGET = "settings_parameter_"
_PARAMETER_NAMES = {
    "default_pv_mw": "Default PV capacity",
    "default_wind_mw": "Default wind capacity",
    "default_elz_mw": "Default electrolyzer capacity",
    "default_storage_kg": "Default storage capacity",
    "default_daily_demand_kg": "Daily hydrogen demand",
    "pv_performance_ratio": "PV performance ratio",
    "pv_temp_coefficient": "PV temperature coefficient",
    "pv_noct": "Nominal operating cell temperature",
    "wind_shear_exponent": "Wind shear exponent",
    "hub_height_m": "Wind turbine hub height",
    "wind_cut_in": "Wind cut-in speed",
    "wind_rated": "Wind rated speed",
    "wind_cut_out": "Wind cut-out speed",
    "sec_kwh_per_kg": "Specific energy consumption",
    "elz_min_load_pct": "Electrolyzer minimum load",
    "storage_min_pct": "Minimum storage level",
    "storage_initial_pct": "Initial storage level",
    "r1_curtailment_pct": "Curtailment threshold",
    "r2_unmet_kg": "Unmet demand threshold",
    "r3_min_utilization_pct": "Minimum utilization threshold",
    "r4_storage_full_pct": "Storage-full threshold",
}
_PARAMETER_GROUPS = (
    ("Plant defaults", (
        "default_pv_mw", "default_wind_mw", "default_elz_mw",
        "default_storage_kg", "default_daily_demand_kg",
    )),
    ("Calculation parameters", (
        "pv_performance_ratio", "pv_temp_coefficient", "pv_noct",
        "wind_shear_exponent", "hub_height_m", "wind_cut_in", "wind_rated",
        "wind_cut_out", "sec_kwh_per_kg", "elz_min_load_pct",
        "storage_min_pct", "storage_initial_pct",
    )),
    ("Recommendation thresholds (R1–R4)", (
        "r1_curtailment_pct", "r2_unmet_kg", "r3_min_utilization_pct", "r4_storage_full_pct",
    )),
)


def _ascii_number(value: float) -> str:
    """Render precise parameter values with grouped Western digits."""
    return format(float(value), ",.12g")


def format_backup_size_mb(size_bytes: int) -> str:
    """Format a backup archive size in mebibytes, shown as MB in the UI."""
    return f"{int(size_bytes) / (1024 * 1024):,.1f} MB"


def _number_from_text(value: str) -> float:
    """Accept Western or Arabic-Indic input while normalizing for validation."""
    normalized = (value.translate(_ARABIC_DIGITS).replace("٫", ".").replace("٬", "")
                 .replace(",", "").replace("−", "-").strip())
    if not normalized:
        raise ValueError("Enter a value for every parameter.")
    try:
        return float(normalized)
    except ValueError as exc:
        raise ValueError("Parameter values must be numbers.") from exc


def _range_hint(key: str) -> str:
    low, high, low_inclusive, high_inclusive = PARAMETER_LIMITS[key]
    left = "[" if low_inclusive else "("
    right = "]" if high_inclusive else ")"
    hint = f"Allowed range: {left}{low:g}, {high:g}{right} {PARAMETER_UNITS[key]}."
    if key == "pv_temp_coefficient":
        hint += " This approved coefficient may be negative."
    if key in {"wind_cut_in", "wind_rated", "wind_cut_out"}:
        hint += " Wind speeds must also satisfy cut-in < rated < cut-out."
    if key in {"storage_min_pct", "storage_initial_pct"}:
        hint += " Minimum storage must be less than initial storage."
    return hint


def _set_flash(kind: str, message: str) -> None:
    st.session_state["settings_flash"] = (kind, message)


def _save_parameters_callback(service: SettingsService, user_id: int) -> None:
    try:
        values = {
            key: _number_from_text(st.session_state.get(f"{_PARAMETER_WIDGET}{key}", ""))
            for key in DEFAULT_PARAMETERS
        }
        changed = service.update_parameters(user_id, values)
        # Rewrite all displayed values as ASCII even if the browser keyboard
        # supplied Arabic-Indic digits.
        for row in service.parameters(user_id):
            st.session_state[f"{_PARAMETER_WIDGET}{row['param_key']}"] = _ascii_number(row["param_value"])
        if changed:
            _set_flash("success", f"Saved {len(changed)} changed parameter(s).")
        else:
            _set_flash("info", "No parameter values changed.")
    except ValueError as exc:
        _set_flash("error", str(exc))
    except Exception as exc:  # noqa: BLE001 - do not expose database details
        _LOG.error("System parameter save failed (%s)", type(exc).__name__)
        _set_flash("error", "Parameters could not be saved. Please try again or contact the administrator.")


def _create_user_callback(service: SettingsService, admin_id: int) -> None:
    state = st.session_state
    password = state.get("settings_create_password", "")
    confirmation = state.get("settings_create_confirm", "")
    try:
        if password != confirmation:
            raise ValueError("Passwords do not match.")
        username = state.get("settings_create_username", "")
        role = state.get("settings_create_role", "planner")
        service.create_user(admin_id, username, role, password)
        _set_flash("success", f"Created account {username.strip()}.")
    except ValueError as exc:
        _set_flash("error", str(exc))
    except Exception as exc:  # noqa: BLE001 - do not expose database details
        _LOG.error("User creation failed (%s)", type(exc).__name__)
        _set_flash("error", "The account could not be created. Please try again.")
    finally:
        # Passwords are not retained in Streamlit session state after submission.
        state["settings_create_password"] = ""
        state["settings_create_confirm"] = ""


def _reset_password_callback(service: SettingsService, admin_id: int) -> None:
    state = st.session_state
    password = state.get("settings_reset_password", "")
    confirmation = state.get("settings_reset_confirm", "")
    try:
        if password != confirmation:
            raise ValueError("Passwords do not match.")
        target_id = state.get("settings_reset_target")
        if target_id is None:
            raise ValueError("Select an existing user.")
        service.reset_password(admin_id, int(target_id), password)
        _set_flash("success", "Password reset. The user can sign in with the new password.")
    except ValueError as exc:
        _set_flash("error", str(exc))
    except Exception as exc:  # noqa: BLE001 - do not expose database details
        _LOG.error("Password reset failed (%s)", type(exc).__name__)
        _set_flash("error", "The password could not be reset. Please try again.")
    finally:
        state["settings_reset_password"] = ""
        state["settings_reset_confirm"] = ""


def _show_flash() -> None:
    message = st.session_state.pop("settings_flash", None)
    if not message:
        return
    kind, text = message
    getattr(st, kind)(text)


def _render_parameters(service: SettingsService, user: User) -> None:
    rows = service.parameters(user.user_id)
    rows_by_key = {row["param_key"]: row for row in rows}
    st.caption(
        "Changes apply to future forecasts and new simulations. Existing saved scenarios and runs remain unchanged. "
        "PV temperature coefficient permits the approved negative derating value."
    )
    with st.form("settings_parameter_form"):
        header = st.columns([1.45, 1.0, 0.65, 2.4])
        for column, label in zip(header, ("Name", "Value", "Unit", "Description")):
            column.markdown(f"**{label}**")
        for group, parameter_keys in _PARAMETER_GROUPS:
            st.markdown(f"##### {group}")
            for parameter_key in parameter_keys:
                row = rows_by_key[parameter_key]
                columns = st.columns([1.45, 1.0, 0.65, 2.4], vertical_alignment="center")
                friendly_name = _PARAMETER_NAMES[parameter_key]
                columns[0].markdown(
                    f"<strong>{html.escape(friendly_name)}</strong><br>"
                    f"<span style='color:#64748B;font-size:.72rem'>{html.escape(parameter_key)}</span>",
                    unsafe_allow_html=True,
                )
                key = f"{_PARAMETER_WIDGET}{parameter_key}"
                if key not in st.session_state:
                    st.session_state[key] = _ascii_number(row["param_value"])
                columns[1].text_input(
                    friendly_name,
                    key=key,
                    label_visibility="collapsed",
                    help=_range_hint(parameter_key),
                )
                columns[2].markdown(html.escape(row["unit"]))
                columns[3].caption(row["description"])
        st.form_submit_button(
            "Save parameters",
            type="primary",
            on_click=_save_parameters_callback,
            args=(service, user.user_id),
        )
    audit = pd.DataFrame([
        {
            "Parameter": row["param_key"],
            "Last updated by": row["updated_by_username"] or "—",
            "Updated at (UTC)": friendly_datetime(row["updated_at"], "UTC"),
        }
        for row in rows
    ])
    with st.expander("Change history"):
        st.dataframe(audit, hide_index=True, width="stretch")


def _render_users(service: SettingsService, user: User) -> None:
    users = service.users(user.user_id)
    st.caption(
        "Passwords require at least 12 characters, including uppercase, lowercase, a number and a symbol; "
        "bcrypt accepts up to 72 UTF-8 bytes. Passwords are stored only as bcrypt hashes."
    )
    st.info(
        "Administrators can delete other accounts only when no linked saved records exist. Self-deletion and "
        "deleting the last administrator are blocked. Role changes are not available. The approved schema does not "
        "record scenario creators, so unrun scenarios are treated as shared."
    )
    with st.expander("Create user", expanded=True):
        with st.form("settings_create_user_form"):
            st.text_input("Username", key="settings_create_username", max_chars=100)
            st.selectbox("Role", ("planner", "viewer", "admin"), key="settings_create_role")
            st.text_input("Password", type="password", key="settings_create_password")
            st.text_input("Confirm password", type="password", key="settings_create_confirm")
            st.form_submit_button(
                "Create user",
                type="primary",
                on_click=_create_user_callback,
                args=(service, user.user_id),
            )
    st.subheader("Existing users")
    user_table = pd.DataFrame([
        {
            "Username": row["username"],
            "Role": row["role"].title(),
            "Created at (UTC)": friendly_datetime(row["created_at"], "UTC"),
        }
        for row in users
    ])
    st.dataframe(user_table, hide_index=True, width="stretch")

    user_by_id = {int(row["user_id"]): row for row in users}
    with st.expander("Reset a password"):
        with st.form("settings_reset_password_form"):
            st.selectbox(
                "User",
                options=list(user_by_id),
                format_func=lambda user_id: user_by_id[user_id]["username"],
                key="settings_reset_target",
            )
            st.text_input("New password", type="password", key="settings_reset_password")
            st.text_input("Confirm new password", type="password", key="settings_reset_confirm")
            st.form_submit_button(
                "Reset password",
                on_click=_reset_password_callback,
                args=(service, user.user_id),
            )

    with st.expander("Delete a user"):
        st.caption(
            "Accounts linked to model training, forecasts, simulation runs, or parameter changes cannot be deleted. "
            "Simulation runs and their results are kept for the audit trail."
        )
        target_id = st.selectbox(
            "User to delete",
            options=list(user_by_id),
            format_func=lambda user_id: user_by_id[user_id]["username"],
            key="settings_delete_target",
        )
        if st.button("Delete user", key="settings_delete_request"):
            st.session_state["settings_delete_confirm_id"] = int(target_id)

        pending_id = st.session_state.get("settings_delete_confirm_id")
        pending = user_by_id.get(int(pending_id)) if pending_id is not None else None
        if pending is not None:
            st.warning(f"Are you sure? This cannot be undone. Delete {pending['username']}?")
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                if st.button("Confirm delete", type="primary", key="settings_delete_confirm"):
                    try:
                        service.delete_user(user.user_id, int(pending_id))
                    except ValueError as exc:
                        st.error(str(exc))
                        st.session_state.pop("settings_delete_confirm_id", None)
                    except Exception as exc:  # noqa: BLE001 - do not expose database details
                        _LOG.error("User deletion failed (%s)", type(exc).__name__)
                        st.error("The account could not be deleted. Please try again.")
                        st.session_state.pop("settings_delete_confirm_id", None)
                    else:
                        _set_flash("success", f"Deleted account {pending['username']}.")
                        st.session_state.pop("settings_delete_confirm_id", None)
                        st.session_state.pop("settings_delete_target", None)
                        st.rerun()
            with cancel_col:
                if st.button("Cancel", key="settings_delete_cancel"):
                    st.session_state.pop("settings_delete_confirm_id", None)
                    st.rerun()


def _render_backups(service: SettingsService, user: User) -> None:
    st.caption(
        "A backup is a timestamped archive containing a consistent SQLite database snapshot and the model files. "
        "Keep archives private because they contain account password hashes."
    )
    if st.button("Create backup", type="primary", key="settings_create_backup"):
        try:
            path = service.create_backup(user.user_id)
            st.success(f"Backup created: {path.name}")
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:  # noqa: BLE001 - do not expose file/database details
            _LOG.error("Manual backup failed (%s)", type(exc).__name__)
            st.error("Backup could not be created. Please try again or contact the administrator.")

    backups = service.backups(user.user_id)
    if not backups:
        st.info("No backups are available yet.")
        return
    table = pd.DataFrame([
        {
            "Backup": item["filename"],
            "Created at (UTC)": friendly_datetime(item["created_at"], "UTC"),
            "Size": format_backup_size_mb(item["size_bytes"]),
        }
        for item in backups
    ])
    st.dataframe(table, hide_index=True, width="stretch")


def render_settings_page(database: DatabaseManager, user: User) -> None:
    """Render UC14 tabs after the page boundary has authorized an administrator."""
    page_header("System Settings", "Manage calculation defaults, account access and backups.", icon="ST")
    _show_flash()
    service = SettingsService(database)
    parameters_tab, users_tab, backups_tab = st.tabs(("Parameters", "Users", "Backups"))
    with parameters_tab:
        _render_parameters(service, user)
    with users_tab:
        _render_users(service, user)
    with backups_tab:
        _render_backups(service, user)
