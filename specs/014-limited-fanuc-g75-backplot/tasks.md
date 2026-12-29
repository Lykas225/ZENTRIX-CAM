# Tasks — limited FANUC G75 turning backplot

- [x] T001 Inspect the exact ZENTRIX two-block G75 output and current strict turning parser.
- [x] T002 Add G75 R / G75 X-P-F pair recognition with pending-block state.
- [x] T003 Validate current X/Z position, R range, integer P, positive feed and reduced final diameter.
- [x] T004 Plot one radial envelope at fixed Z and update modal X for subsequent moves.
- [x] T005 Keep G76 and other cycles blocked; leave milling parser unchanged.
- [x] T006 Add parser regression tests for two positions, invalid parameters, incomplete pairs and unsupported G76.
- [x] T007 Update UI warning, README, architecture and the prior turning-backplot limitations.
- [x] T008 Run targeted/full Linux pytest, CodeQL and Windows Portable workflow.
- [x] T009 Complete the convergence review with exact CI and artifact evidence.

## Definition of Done

- Only the exact generated two-block G75 form is accepted.
- Each cycle appears as one radial envelope at its programmed Z.
- The preview explicitly says that P pecks and R retracts are not simulated.
- G76 and all unsupported canned cycles remain blocked.
- Linux, CodeQL and Windows Portable CI pass.


## Verified CI evidence — 2026-12-29

- Linux tests run #84 ([52508747866](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52508747866)): **815 passed**.
- CodeQL run #261 ([52508747853](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52508747853)): Python and GitHub Actions analyses passed.
- Windows Portable Build #453 ([52508747805](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52508747805)): CAM core tests, Qt/VTK startup checks, PyInstaller, ZIP verification, packaged EXE smoke-test and artifact upload all passed.
- Portable artifact ID: `18139009110`, `ZENTRIX_CAM_Windows11_Portable`, 195,570,799 bytes, expires 2027-01-28.
- ZIP SHA-256: `2820b47fe4e8852a4f12ab0143eb103ebd8abf088f624225defbce5476c282f1`.
- G75 parser implementation commit: `3db0ecfb6173eb11fd7759bb052be6053da5b0d9`; strict turning G75 allow-list correction: `77493b0f22c95f431aeb4d6ad7d9e3427eea5591`.

**Convergence:** Complete.
