# Approved design decisions

The updated `Chapter4_Design_Revised_(1)` document supersedes the earlier
Chapter 4. The user's explicit approvals override remaining textual differences.

- Clip solar capacity factor to [0, 1].
- After limiting production to available storage, turn off the electrolyzer if
  limited power is below minimum load; count unused energy as curtailed.
- UC04 may activate the baseline. Record TC19's genuine measured outcome even
  if its acceptance targets fail. Never alter data to manufacture a pass.
- TC22 benchmarks a genuine historical year of WEATHER_DATA capacity factors;
  the application forecast horizon remains 1–7 days.
- Viewer: Login, Dashboard, History and Reports only, read-only (export allowed).
- R4: storage full more than threshold → increase storage capacity or hydrogen
  demand (offtake); medium priority.
- `src/dashboard.py` and `src/domain.py` are approved structure additions.
- Manual backup and pre-retraining automatic backup; weekly backup is a
  documented operating procedure, not a scheduled job.
- Keep exactly the approved schema. Historical parameter snapshots are a known
  reproducibility limitation to discuss in the academic report.
- NASA timestamps remain local solar time (LST), labelled throughout. Lag
  features are based on elapsed hours, never row offsets.
- Demo credentials may be documented; no plaintext password persistence in the
  database, application state or logs.
- Do not deploy. Decide durable storage later.
- Local Git commits only until the user connects GitHub after Phase 1.
- Work phase by phase; stop after each phase for review and approval.
