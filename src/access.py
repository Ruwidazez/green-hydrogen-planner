"""Streamlit boundary authorization, repeated inside every page."""
import streamlit as st
from src.auth import User, session_user
from src.db import DatabaseManager


def require_page(page: str) -> User:
    """Stop before rendering data if the current identity lacks permission."""
    user = session_user(st.session_state, DatabaseManager())
    if user is None or not user.can_access(page):
        st.error("Access denied")
        st.stop()
    return user
