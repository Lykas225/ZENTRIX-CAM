# Tasks — separate remaining-stock mesh after OD parting

- [x] T001 Specify exact-gap and disconnected-mesh behavior and CNC safety exclusions.
- [x] T002 Add exact cutoff-band boundaries and adjacent samples to the axis grid.
- [x] T003 Remove the full cross-section through the cutoff band with no numerical core.
- [x] T004 Build separate connected surface meshes for each remaining axial interval.
- [x] T005 Expose gap bands and mesh component count in the result and UI.
- [x] T006 Run one-gap, multi-gap, exact-boundary and sample-budget regression tests; **755 Linux tests passed in 7.20 s** on commit 4908001.
- [x] T007 Update Russian README and CAM architecture documentation.
- [x] T008 Verify Linux tests, CodeQL, Windows startup, Portable ZIP integrity and packaged EXE smoke test on main commit `490800161e35dd374843e91872e4f469c76dd586`.
