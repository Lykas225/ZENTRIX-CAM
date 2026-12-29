# Tasks: Limited FANUC Turning NC Backplot

- [x] T001 Inspect the existing milling NC backplot parser, FANUC turning writer and viewport overlay.
- [x] T002 Add a strict two-axis turning G00/G01 parser with absolute metric mode checks.
- [x] T003 Convert programmed diameter X to radial X/2 and preserve G54-relative Z.
- [x] T004 Add automatic dispatch using the explicit ZENTRIX turning header only; reject unmarked generic G18 programs.
- [x] T005 Apply WCS translation and add a turning-specific UI label/note.
- [x] T006 Add parser, dispatch, unsupported-cycle and Qt overlay regression tests.
- [x] T007 Document the supported turning backplot subset and limitations.
- [ ] T008 Re-run targeted tests, full pytest, CodeQL and Windows portable CI after the G76 extension and strict-header dispatch changes.
- [ ] T009 Record exact evidence and close convergence.

## Verified CI evidence

- Linux tests run #77: 801 passed in 5.41 seconds on `c9446bcd5c62cd7a0e47ea7c1589b6bce7773245`.
- CodeQL run #254: Python and Actions analyses successful.
- Windows Portable Build #446: CAM core tests, Qt/VTK startup checks, PyInstaller, ZIP verification and packaged EXE smoke-test all successful.
- Windows artifact ID: `18138830132`.

## Supported turning dialect and limitations

Backplot reads the restricted metric, absolute two-axis FANUC turning G00/G01 subset. X diameter is displayed as radial X/2 on one side of the spindle centerline; Z is translated using the selected G54 WCS. Only the generated two-block G75 and G76 subsets are accepted; all other turning canned cycles remain rejected. This preview is not a controller simulator or a safety approval.
