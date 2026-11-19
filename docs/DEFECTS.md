# Defect register

Every fixed defect is recorded here, including development defects.

| ID | Date | Symptom | Cause | Fix | Affected test |
|---|---|---|---|---|---|
| D001 | 2026-11-18 | Component tests could not find app/page files | Streamlit 1.67 resolves relative AppTest paths from the calling test module | Use absolute project-root paths in component tests | TC01, TC02, TC13; page component checks |
| D002 | 2026-11-18 | Sidebar logo did not render during integration | Shared logo helper returns HTML instead of writing to Streamlit | Explicitly render returned HTML | Authenticated shell |
| D003 | 2026-11-18 | Page shells described unapproved scope and omitted phase labels | Generic design-shell text did not match approved phase definitions | Replace with exact approved per-page descriptions and phase numbers | Page component checks |
| D004 | 2026-11-18 | Preview launcher could not find the script | Managed service starts from the artifact directory, not repository root | Point service command to the root launcher using its relative path | Preview startup health check |
| D005 | 2026-11-18 | Authenticated shell component test showed a generic error | Streamlit AppTest supplies no browser context URL | Treat absent test context URL as the root route | Authenticated shell |
| D006 | 2026-11-18 | Preview emitted filesystem event overflow warnings | Automatic file watching traversed the large workspace | Disable automatic filesystem watching; restart the managed service after changes | Preview startup |
| D007 | 2026-11-18 | Model location foreign key lacked a full index | Existing location/target model index covered active rows only | Add a non-partial location foreign-key index | Schema index checks |
| D008 | 2026-11-18 | Login screenshot exposed legacy page names in the sidebar | Navigation was registered only after authentication, allowing automatic pages-folder discovery on first load | Register a hidden login-only navigation tree before authentication | Login component; desktop/mobile preview |
| D009 | 2026-11-19 | Empty analytics exposed literal None and other sentinels | Raw values were embedded directly in cards | Shared display formatter masks missing, non-finite and boolean analytics while preserving zero and numeric units | Safe-display regressions; empty Dashboard component |
| D010 | 2026-11-19 | Branding appeared below navigation; groups disagreed with references | Streamlit inserts automatic sidebar navigation above authored content; incorrect metadata | Hidden router with explicit role-filtered page links after branding; correct Forecast, History and Reports groups | Navigation metadata; signed-in desktop/mobile review |
| D011 | 2026-11-19 | First development import transaction failed | Nine SQL placeholders were supplied for eight weather columns | Match placeholders to the eight parameterized values | TC03, TC14; atomic persistence regressions |
| D012 | 2026-11-19 | Completed imports still said no rows had been written | Preview-only status text did not inspect completion state | Show saved status after commit; include cleaned date coverage | Import component rerun/idempotence checks |
| D013 | 2026-11-19 | Phone navigation could not reopen; heading was obscured | Hiding the entire toolbar removed Streamlit's expand-sidebar control; mobile top padding was too small | Keep native toolbar/expand control and reserve mobile header space | Targeted signed-in phone sidebar verification |
| D014 | 2026-11-19 | Current sidebar link stayed blue-grey rather than teal; desktop logout required scrolling | Page links have no aria-current attribute; default sidebar gaps were too large | Assign an active-link container from the actual router selection, style that marker, reduce sidebar gaps | Targeted desktop/phone sidebar verification |
| D015 | 2026-11-19 | Cold protected deep links lost their route with a Page not found dialog | Only the root login route was registered before authentication | Register login-only handlers for known routes, preserving post-login role denial without exposing protected implementations | Login/component regressions; targeted viewer cold-link verification |
