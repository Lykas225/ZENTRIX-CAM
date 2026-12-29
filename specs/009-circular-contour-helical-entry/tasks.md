# Tasks — helical entry for circular contours

- [x] T001 Inspect circular-contour geometry, common validation, operation records, UI and existing tests.
- [x] T002 Specify one-turn ramp geometry, continuous depth sequence, 3° slope guard, backwards compatibility and CNC safety boundaries.
- [x] T003 Plan the core, persistence, UI and regression changes.
- [x] T004 Add optional vertical/helix entry mode and conditional center-cutting validation.
- [x] T005 Add conservative chordal slope preflight, continuous multi-level sequencing and move-budget accounting.
- [x] T006 Add UI control, strategy visibility, operation capture/restore and dispatch.
- [x] T007 Add geometry, slope-limit, no-center-cut, invalid-enum and legacy-restore tests.
- [x] T008 Add end-to-end GUI, generic NC preview and .zcam save/reopen coverage.
- [x] T009 Update README and CAM architecture documentation.
- [ ] T010 Run targeted and full Linux pytest, CodeQL, Windows GUI startup probes, portable ZIP verification and packaged EXE smoke-test.
- [ ] T011 Complete requirement-to-evidence convergence review with exact commit, workflow and artifact IDs.

## Definition of Done

- Helical entry is generated as a continuous one-turn-per-level ramp plus a full-depth contour lap at each level.
- The actual chordal ramp angle is no greater than 3°.
- Vertical entry and older .zcam behavior remain unchanged.
- UI and operation persistence preserve the selected mode.
- Linux, CodeQL and Windows portable CI pass.
- No machine-specific NC-readiness or postprocessor restrictions are relaxed.
