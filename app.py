"""Streamlit entry point: authentication gate and approved role navigation."""
import streamlit as st
from src.auth import User, session_user, utc_now
from src.db import DatabaseManager
from src.dashboard import Dashboard
from src.logging_config import configure_logging
from src.ui.theme import apply_theme, logo

st.set_page_config(page_title="Green Hydrogen Planner", page_icon=":material/eco:", layout="wide")
apply_theme()
logger = configure_logging()
database = DatabaseManager()

def show_login() -> None:
    """Render the only registered route for an unauthenticated visitor."""
    if st.session_state.pop("session_expired", False):
        st.warning("Your session expired after 30 minutes of inactivity. Please sign in again.")
    credentials = Dashboard(database, None).show_login()
    if credentials is not None:
        identity = User.login(database, *credentials)
        if identity:
            st.session_state.clear()
            st.session_state["user_id"] = identity.user_id
            st.session_state["last_activity"] = utc_now().isoformat()
            st.rerun()
        else:
            st.error("Invalid username or password")


def main() -> None:
    """Render login or authenticated navigation; never auto-seed accounts."""
    if not database.db_path.exists():
        st.error("The database is not initialized. Run: python database/seed.py")
        return
    user = session_user(st.session_state, database)
    if user is None:
        # Always register navigation, even before login. Otherwise Streamlit's
        # legacy pages/ discovery exposes every page name in the login sidebar.
        # Route known deep links to login too, without registering any protected
        # page implementation. This preserves the URL for post-login denial.
        from src.navigation import PAGE_DEFINITIONS
        login_page = st.Page(show_login, title="Sign in", default=True)
        def redirect_to_login() -> None:
            st.switch_page(login_page)
        paths = {path for _, path, *_ in PAGE_DEFINITIONS}
        paths.update(key for key, *_ in PAGE_DEFINITIONS)
        paths.add("app")
        login_routes = [login_page] + [
            st.Page(redirect_to_login, title="Sign in", url_path=path)
            for path in sorted(paths)]
        st.navigation(login_routes, position="hidden").run()
        return
    # Explicit direct-link denial: restricted pages are not registered for a role.
    from src.navigation import PAGE_DEFINITIONS
    requested = (st.context.url or "/").split("?")[0].rstrip("/").rsplit("/", 1)[-1]
    restricted_paths = {p[1]: p[0] for p in PAGE_DEFINITIONS if not user.can_access(p[0])}
    if requested in restricted_paths:
        st.error("Access denied")
        return
    with st.sidebar:
        st.markdown(logo(), unsafe_allow_html=True)
        st.caption("RENEWABLES · HYDROGEN · PLANNING")
        st.divider()
    groups: dict[str, list] = {}
    for key, path, title, icon, group, phase in PAGE_DEFINITIONS:
        if user.can_access(key):
            groups.setdefault(group, []).append(st.Page(
                f"pages/{key}.py", title=title, icon=f":material/{icon}:",
                url_path=path, default=key == "dashboard"))
    # Streamlit's automatic navigation is inserted ABOVE sidebar content.
    # A hidden router plus explicit page links gives a real branding-first DOM.
    navigation = st.navigation(groups, position="hidden")
    with st.sidebar:
        for group, pages in groups.items():
            st.caption(group.upper())
            for page in pages:
                marker = "ghp-nav-active" if page.url_path == navigation.url_path else f"ghp-nav-{page.url_path}"
                with st.container(key=marker):
                    st.page_link(page, use_container_width=True)
    @st.fragment(run_every="30s")
    def enforce_inactivity_timeout() -> None:
        """Check idle expiry without extending it via background polling."""
        if session_user(st.session_state, database, touch=False) is None:
            st.rerun()

    enforce_inactivity_timeout()
    with st.sidebar:
        st.divider()
        st.markdown(f"**{user.username}**")
        st.badge("Administrator" if user.role == "admin" else user.role.title(), color="green")
        st.caption("NASA local solar time (LST)")
        st.caption("PHASE 4 · SIMULATION")
        if st.button("Log out", icon=":material/logout:", use_container_width=True):
            User.logout(st.session_state)
            st.rerun()
    navigation.run()


try:
    main()
except Exception as error:
    # Never log exception text, which could include supplied values or passwords.
    logger.error("Application operation failed (%s)", type(error).__name__)
    st.error("We couldn't complete that action. Please try again or contact the administrator.")
