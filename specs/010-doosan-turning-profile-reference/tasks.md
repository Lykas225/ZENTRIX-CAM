# Tasks: Doosan Turning Profile Reference

- [x] T001 Confirm the public Autodesk card ID and documented turret/mode guidance.
- [x] T002 Add the verified card ID and profile URL to the standalone Doosan Turning entry.
- [x] T003 Record the documented FANUC A/B/C and turret 0/101/102/103/104 mapping.
- [x] T004 Keep unconfirmed version, minimum engine revision and extension unset.
- [x] T005 Add regression coverage for profile category, source URL and metadata-only status.
- [x] T006 Update Doosan and general post catalog documentation.
- [x] T007 Run targeted post-profile tests and the full Linux, CodeQL and Windows portable CI suite. Linux run #77 (801 passed), CodeQL #254 passed, Windows Portable #446 passed on main.
- [x] T008 Record exact verification evidence and close convergence.

## Verification Evidence — 2026-12-29

- Verified card/profile implementation is present in main before CI head `c9446bcd5c62cd7a0e47ea7c1589b6bce7773245`.
- Linux tests run #77: [52504574179](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574179) — 801 passed in 5.41s.
- CodeQL run #254: [52504574177](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574177) — Python and Actions analyses succeeded.
- Windows Portable run #446: [52504574207](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574207) — CAM tests, GUI startup diagnostics, PyInstaller, ZIP verification, packaged EXE smoke-test and artifact upload all passed.

## Definition of Done

- Doosan Turning has a verifiable Autodesk card URL and documented property map.
- It remains separate from VMC and Mill/Turn.
- Unknown metadata is not inferred.
- No execution or production-ready status is introduced.
