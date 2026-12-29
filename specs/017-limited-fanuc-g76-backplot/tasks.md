# Tasks — limited FANUC G76 turning backplot

- [x] T001 Inspect the exact two-block G76 format emitted by the ZENTRIX turning post.
- [x] T002 Add explicit G76 input-unit marker recognition and supported-unit validation.
- [x] T003 Validate the first and second G76 blocks, including P/Q integer increments and diameter/depth consistency.
- [x] T004 Render the G76 cycle as a radial entry plus an axial root-diameter envelope.
- [x] T005 Keep G76 time at zero and warn that helix, phase, pass sequence and pull-out are not reconstructed.
- [x] T006 Add parser tests for valid cycles, precision, missing marker, incomplete pairs and malformed parameters.
- [x] T007 Add GUI coverage for the G76 envelope/helix limitation message and document the subset.
- [ ] T008 Re-run targeted tests, full Linux pytest, CodeQL and Windows Portable CI on the final commit.
- [ ] T009 Review exact CI evidence; keep machine/controller validation explicitly separate.

## Definition of Done

- Only the exact documented two-block ZENTRIX G76 format is accepted.
- The unit marker is mandatory and P/Q are interpreted only using the declared radial increment.
- Backplot is a connected line envelope, not a helical thread simulation.
- Unsupported G71–G74 and all other unimplemented canned cycles remain blocked.
- Linux, CodeQL and Windows Portable CI pass on the final commit.
