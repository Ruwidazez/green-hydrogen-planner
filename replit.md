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
- Phase 2 Data is implemented for review. Stop; do not implement Phase 3 until approved.
- Commit locally; no GitHub push until the user connects the repository.
- No deployment. Published storage design remains undecided.
- Exactly 11 database tables and approved columns; no parameter snapshots.
- Viewer can access only Login, Dashboard, History and Reports (read-only).
- No fabricated analytics. Later-phase pages are explicit empty shells.
- Pages delegate to services; keep processing outside page files.
- Use cost-12 bcrypt, 5-failure/15-minute lockout, 30-minute inactivity timeout.
- Record each fixed defect in `docs/DEFECTS.md`.

## Layout
The actual app is root `app.py`, `src/`, `pages/`, `database/`.
The artifact service runs this Python app. React/API/canvas workspace scaffolds
are not used by the product runtime. Leave unrelated scaffold libraries alone.
Dependency versions are pinned in `requirements.txt`.

## Current review
`docs/PHASE2_REVIEW.md` covers real sample provenance, measured checks and the
manual review checklist. Phase 1's checklist is historical; its presentation
corrections are included in Phase 2. The approved decision record is unchanged.
