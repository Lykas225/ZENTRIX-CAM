# Implementation Review — global 3-axis ramp-angle guard

**Review date:** 2026-12-29  
**Implementation commit:** `e070b1a20c1e2beced7680495e24cc4bef2ca841`  
**Verified main head:** `c9446bcd5c62cd7a0e47ea7c1589b6bce7773245`  
**Status:** Converged — Linux, CodeQL and Windows Portable CI passed.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001/FR-002 global 3° cut-segment guard | Passed | Shared toolpath validator calculates angle using XY chord length and Z drop. |
| FR-003 vertical-only plunge handling | Passed | New check runs only when both XY and Z change. |
| FR-004 horizontal, rapid, feed and envelope checks | Passed | Existing validator branches remain in place. |
| FR-005 circular-pocket helical preflight | Passed | Generator uses chordal polyline length and checks each depth-level drop before building moves. |
| FR-006 move-budget accounting | Passed | Counts the extra helix positioning and full orbit segments. |
| FR-007 UI and documentation | Passed | Selector shows the 3° ceiling; README and architecture describe it. |
| FR-008 NC restrictions | Preserved | No postprocessor or NC-readiness logic was changed. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 safe linear ramp accepted | Passed | Validator regression test with a 2.39° cut. |
| AC-002 steep linear ramp rejected | Passed | Validator regression test with a 5.71° cut. |
| AC-003 steep circular-pocket helix rejected | Passed | Generator preflight test with 0.5 mm step-down. |
| AC-004 shallow circular-pocket helix accepted | Passed | Generator continuity and validator test with 0.25 mm step-down. |
| AC-005 vertical/horizontal handling preserved | Passed | Existing plunge, horizontal path and operation tests. |
| AC-006 full CI | Passed | Linux run #77 (801 tests), CodeQL #254, Windows Portable Build #446. |

## CI and distribution evidence

- Linux: [run #77](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574179) — **801 passed in 5.41s**.
- CodeQL: [run #254](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574177) — Python and Actions analyses succeeded.
- Windows: [Portable Build #446](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574207) — all stages succeeded.
- Portable archive: artifact `18138830132`, ZIP verification and packaged EXE startup smoke-test passed.

## Residual limitations

The 3° ceiling is a generic software constraint, not a cutter-manufacturer capability database. It does not replace checking ramp capability, engagement, fixtures or the machine. The validator checks each linear segment in the neutral path; it does not simulate full machine kinematics or a continuous swept volume.

**Convergence:** Complete.
