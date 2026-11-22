# Green Hydrogen Planner

Python 3.11 / Streamlit / SQLite academic project. Follow the updated approved
Chapter 4 and `docs/APPROVED_DECISIONS.md`. Do not substitute React, PostgreSQL,
Clerk or Replit Auth for the explicitly requested stack.

## Run
- `python database/seed.py` — initialize missing defaults and hashed demo users
- `streamlit run app.py` — portable local launch
- `bash scripts/run_streamlit.sh` — managed preview; reads PORT
- `python -m pytest -q` — isolated temporary-database tests
- `python scripts/download_nasa.py` — genuine annual NASA POWER CSV, default Duqm 2023–2024

## Boundaries
- Phases 1–3 are approved. Phase 4 Simulation is implemented for review.
- Stop after Phase 4; do not implement Phase 5 without user approval.
- Commit locally; no GitHub push until the user connects the repository.
- No deployment. Published storage design remains undecided.
- Exactly 11 database tables and approved columns; no parameter snapshots.
- Viewer can access only Login, Dashboard, History and Reports (read-only).
- No fabricated analytics. Reports and System Settings remain Phase 5 shells.
- Pages delegate to services; keep processing outside page files.
- Use cost-12 bcrypt, 5-failure/15-minute lockout, 30-minute inactivity timeout.
- Record each fixed defect in `docs/DEFECTS.md`.

## Layout
The actual app is root `app.py`, `src/`, `pages/`, `database/`.
The artifact service runs this Python app. React/API/canvas workspace scaffolds
are not used by the product runtime. Leave unrelated scaffold libraries alone.
Dependency versions are pinned in `requirements.txt`.

## Current review
`docs/PHASE4_REVIEW.md` records simulation measurements and the current review checklist.
`docs/PHASE3_REVIEW.md` retains the real model measurements and prior checklist.
The earlier phase checklists remain historical. The approved decision record
is unchanged. TC19 may genuinely fail; activate the lower-RMSE baseline honestly.
