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
- [x] T010 Run targeted and full Linux pytest, CodeQL, Windows GUI startup probes, portable ZIP verification and packaged EXE smoke-test.
- [x] T011 Complete requirement-to-evidence convergence review with exact commit, workflow and artifact IDs.

## Definition of Done

- Helical entry is generated as a continuous one-turn-per-level ramp plus a full-depth contour lap at each level.
- The actual chordal ramp angle is no greater than 3°.
- Vertical entry and older .zcam behavior remain unchanged.
- UI and operation persistence preserve the selected mode.
- Linux, CodeQL and Windows portable CI pass.
- No machine-specific NC-readiness or postprocessor restrictions are relaxed.


## Verification Evidence — 2026-12-29

- Implementation commit: `033f2347c3ae5a25b79fbbd184e44adb847f19ac`.
- Linux tests run #67 (`52494407959`): success, **793 passed in 8.08s**.
- CodeQL run #244 (`52494407965`): success.
- Windows Portable run #436 (`52494407956`): success. CAM tests, GUI startup diagnostics, PyInstaller build, portable ZIP verification, packaged EXE 15-second startup smoke-test, and artifact upload all passed.
- Artifact: `ZENTRIX_CAM_Windows11_Portable`, ID `18134046162`, 195,554,601 bytes, expires 2027-01-28.
- Downloaded product ZIP independently passed `unzip -t`; it contains 2,182 files including `ZENTRIX_CAM.exe` (15,286,132 bytes).

These checks establish automated build and startup behavior on the GitHub Windows runner. They do not prove compatibility with a specific CNC machine, validate a postprocessor, or replace a controlled machine simulation and prove-out.
