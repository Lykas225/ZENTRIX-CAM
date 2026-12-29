# Implementation Review — global 3-axis ramp-angle guard

**Review date:** 2026-12-29  
**Implementation commit:** e070b1a20c1e2beced7680495e24cc4bef2ca841  
**Status:** Implemented; automated CI pending.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001/FR-002 global 3° cut-segment guard | Implemented | toolpath validator calculates angle using XY chord length and Z drop. |
| FR-003 vertical-only plunge handling | Preserved | New check runs only when both XY and Z change. |
| FR-004 horizontal, rapid, feed and envelope checks | Preserved | Existing validator branches remain in place. |
| FR-005 circular-pocket helical preflight | Implemented | Generator uses chordal polyline length and checks each depth-level drop before building moves. |
| FR-006 move-budget accounting | Implemented | Counts the extra helix positioning and full orbit segments. |
| FR-007 UI and documentation | Implemented | Selector shows the 3° ceiling; README and architecture describe it. |
| FR-008 NC restrictions | Preserved by scope | No postprocessor or NC-readiness logic was changed. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 safe linear ramp accepted | Test added | Validator test with a 2.39° cut. |
| AC-002 steep linear ramp rejected | Test added | Validator test with a 5.71° cut. |
| AC-003 steep circular-pocket helix rejected | Test added | Generator test with 0.5 mm step-down. |
| AC-004 shallow circular-pocket helix accepted | Test added | Generator continuity and validator test with 0.25 mm step-down. |
| AC-005 vertical/horizontal handling preserved | Test coverage retained | Existing plunge, horizontal path and operation tests. |
| AC-006 full CI | Pending | Awaiting Linux, CodeQL and Windows Portable workflows. |

## Residual limitations

The 3° ceiling is a generic software constraint, not a cutter-manufacturer capability database. It does not replace checking ramp capability, engagement, fixtures or the machine. The validator checks each linear segment in the neutral path; it does not simulate full machine kinematics or a continuous swept volume.

**Convergence:** Pending CI.
