# Tasks — global 3-axis ramp-angle guard

- [x] T001 Inspect neutral toolpath validator and current facing, pocket and circular helix generators.
- [x] T002 Add the global 3° guard for every simultaneous XY/Z linear cutting move.
- [x] T003 Add circular-pocket helix preflight using the actual chordal path length.
- [x] T004 Correct helical move-budget accounting.
- [x] T005 Add validator and circular-pocket safe/unsafe regression tests.
- [x] T006 Update the circular-pocket UI label and CAM documentation.
- [x] T007 Run targeted and full Linux pytest, CodeQL and Windows portable build.
- [x] T008 Complete requirement-to-evidence convergence review.

## Verified CI evidence

- Linux tests run #77: 801 passed in 5.41 seconds on `c9446bcd5c62cd7a0e47ea7c1589b6bce7773245`.
- CodeQL run #254: Python and Actions analyses successful.
- Windows Portable Build #446: CAM core tests, Qt/VTK startup checks, PyInstaller, ZIP verification and packaged EXE smoke-test all successful.
- Windows artifact ID: `18138830132`.

## Definition of Done

- All simultaneous XY/Z cutting segments obey the 3° software limit.
- Circular-pocket helical entry is preflighted before toolpath allocation.
- Pure vertical and horizontal move handling is unchanged.
- Tests and all CI gates pass.
- No machine-specific NC-readiness claims are added.
