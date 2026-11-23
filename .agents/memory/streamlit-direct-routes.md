---
name: Streamlit direct-page redirects
description: Handling signed-out requests to legacy Streamlit page URLs alongside app.py navigation.
---

When an unauthenticated request enters a legacy page script directly, use the shared page guard to switch back to the main app's sign-in route before rendering protected content. Keep role-based "Access denied" behavior for authenticated users.

**Why:** Streamlit can execute a legacy page URL without running the hidden router in `app.py`, exposing the default page list. `st.switch_page("app.py")` returns the real app to its sign-in route; an AppTest launched as the page itself does not register that main route.

**How to apply:** Test the guard's route choice in a unit test, and verify real direct URLs in the running app at desktop and phone sizes.
