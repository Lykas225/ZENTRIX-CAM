# Tasks — limited FANUC G75 turning backplot

- [x] T001 Inspect the exact ZENTRIX two-block G75 output and current strict turning parser.
- [x] T002 Add G75 R / G75 X-P-F pair recognition with pending-block state.
- [x] T003 Validate current X/Z position, R range, integer P, positive feed and reduced final diameter.
- [x] T004 Plot one radial envelope at fixed Z and update modal X for subsequent moves.
- [x] T005 Keep G76 and other cycles blocked; leave milling parser unchanged.
- [x] T006 Add parser regression tests for two positions, invalid parameters, incomplete pairs and unsupported G76.
- [x] T007 Update UI warning, README, architecture and the prior turning-backplot limitations.
- [ ] T008 Run targeted/full Linux pytest, CodeQL and Windows Portable workflow.
- [ ] T009 Complete the convergence review with exact CI and artifact evidence.

## Definition of Done

- Only the exact generated two-block G75 form is accepted.
- Each cycle appears as one radial envelope at its programmed Z.
- The preview explicitly says that P pecks and R retracts are not simulated.
- G76 and all unsupported canned cycles remain blocked.
- Linux, CodeQL and Windows Portable CI pass.
