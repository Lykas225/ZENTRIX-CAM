# Tasks — global 3-axis ramp-angle guard

- [x] T001 Inspect neutral toolpath validator and current facing, pocket and circular helix generators.
- [x] T002 Add the global 3° guard for every simultaneous XY/Z linear cutting move.
- [x] T003 Add circular-pocket helix preflight using the actual chordal path length.
- [x] T004 Correct helical move-budget accounting.
- [x] T005 Add validator and circular-pocket safe/unsafe regression tests.
- [x] T006 Update the circular-pocket UI label and CAM documentation.
- [ ] T007 Run targeted and full Linux pytest, CodeQL and Windows portable build.
- [ ] T008 Complete requirement-to-evidence convergence review.

## Definition of Done

- All simultaneous XY/Z cutting segments obey the 3° software limit.
- Circular-pocket helical entry is preflighted before toolpath allocation.
- Pure vertical and horizontal move handling is unchanged.
- Tests and all CI gates pass.
- No machine-specific NC-readiness claims are added.
