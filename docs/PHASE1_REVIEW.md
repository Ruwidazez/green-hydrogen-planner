# Phase 1 review checklist

**Historical checklist.** Phase 2 now includes the requested Phase 1 display,
branding/navigation and shared-style corrections, plus functioning data import.
Use `PHASE2_REVIEW.md` for the current review and verification results.

Phase 1 is the foundation, not the completed analytics product. Later-phase pages
are intentionally empty shells. No deployment or GitHub push was performed.

## Review using Preview
1. Sign in as `admin` with the documented demo password in README.
2. Confirm all nine authenticated pages appear, grouped under Overview,
   Data & Model, Planning and Administration.
3. Open each page. Dashboard must show the real empty dataset; each remaining
   page must identify the phase that will implement it. No made-up analytics.
4. Log out. Sign in as `planner`. Import, Training and Settings must be absent.
5. Log out. Sign in as `viewer`. Only Dashboard, History and Reports may appear.
6. As viewer, visit `/import-data`, `/forecast` or `/compare` directly.
   It must display “Access denied”, without exposing restricted page content.
7. Sign in with a wrong password: the message must be
   “Invalid username or password”, with no traceback.
8. For a chosen demo account, enter a wrong password five consecutive times.
   Even its correct password must fail for 15 minutes. Use another account to
   continue reviewing; avoid resetting the seed to bypass lockout.
9. Leave an authenticated session untouched for 30 minutes. It must return to
   login within the next 30-second expiry check. Reloading also may require
   login because Streamlit sessions are browser-connection bound.
10. Review the sign-in layout at a narrow phone width.

## Automated checks
`python -m pytest -q` uses temporary databases and a controlled clock for timeout
and lockout checks. It includes Streamlit page/component tests, not browser E2E.
TC01, TC02, TC13 and TC23 are covered in this phase, with additional schema,
seeding and security checks. Other TC IDs remain deferred, not silently passed.

## Verification limits
Desktop and phone login layouts are inspected through Preview screenshots.
Authenticated UI paths are verified through Streamlit component tests; the
signed-in UI has not been visually verified in a browser.

## Remaining phases (at the time of the Phase 1 handoff)
Data → Model → Simulation → Reports/settings → Quality.
Each phase requires the user's separate approval. The current test runner and
evaluation scripts are reserved modules until their assigned phase. The NASA
downloader is now implemented in Phase 2.
