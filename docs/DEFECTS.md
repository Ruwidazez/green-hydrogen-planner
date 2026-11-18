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
