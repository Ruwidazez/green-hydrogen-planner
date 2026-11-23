"""Streamlit boundary authorization, repeated inside every page."""
import streamlit as st
from src.auth import User, session_user
from src.db import DatabaseManager


def require_page(page: str) -> User:
    """Stop before rendering data if the current identity lacks permission."""
    user = session_user(st.session_state, DatabaseManager())
    if user is None:
        # Legacy direct /pages/... URLs can execute a page before app.py's
        # navigation is selected. Return to the hidden sign-in router instead
        # of exposing Streamlit's automatic page list or a raw denial page.
        st.switch_page("app.py")
        st.stop()
    if not user.can_access(page):
        st.error("Access denied")
        st.stop()
    return user
