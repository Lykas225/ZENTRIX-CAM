# Tasks: Limited FANUC Turning NC Backplot

- [x] T001 Inspect the existing milling NC backplot parser, FANUC turning writer and viewport overlay.
- [x] T002 Add a strict two-axis turning G00/G01 parser with absolute metric mode checks.
- [x] T003 Convert programmed diameter X to radial X/2 and preserve G54-relative Z.
- [x] T004 Add automatic dispatch using the explicit ZENTRIX turning header.
- [x] T005 Apply WCS translation and add a turning-specific UI label/note.
- [x] T006 Add parser, dispatch, unsupported-cycle and Qt overlay regression tests.
- [x] T007 Document the supported turning backplot subset and limitations.
- [ ] T008 Run targeted tests, full pytest, CodeQL and Windows portable CI on main.
- [ ] T009 Record exact evidence and close convergence.
