# Implementation Review: 2D Circular Contour Milling

**Review date:** 2026-12-29  
**Implementation branch:** main  
**Implementation status:** Code and regression tests committed; CI evidence pending.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 external/internal circular strategy | Implemented | Strategy selector and generate_circular_contour_toolpath. |
| FR-002 software cutter offset | Implemented | External radius = part + tool; internal radius = part − tool; radius assertions in unit tests. |
| FR-003 invalid inputs rejected | Implemented | Boolean/non-finite, mode, diameter and tolerance tests. |
| FR-004 stock envelope checked | Implemented | Full external cutter envelope and internal part bounds checked before moves are built. |
| FR-005 chord and move budgets bounded | Implemented | Chord-error segment count, max segments and total move budget. |
| FR-006 connected depth passes and safe retract | Implemented | Closed XY path at every depth and safe-Z retract; centre-cutting tool required. |
| FR-007 UI and project persistence | Implemented | UI controls, capture/restore, operation record and end-to-end round-trip test. |
| FR-008 generic linear NC only | Preserved | Existing generic G0/G1 writer consumes the neutral path; no arcs/compensation introduced. |
| FR-009 machine-specific gates unchanged | Preserved by scope | No post profile or Mill/Turn readiness code changed. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 external offset and closed path | Test added | test_external_circular_contour_offsets_cutter_outward_and_closes; CI pending. |
| AC-002 internal offset and small-hole rejection | Test added | test_internal_circular_contour_offsets_cutter_inward, undersize case; CI pending. |
| AC-003 invalid inputs, tolerance, segments and stock bounds | Test added | Focused parameter and envelope tests; CI pending. |
| AC-004 UI only displays relevant controls and restores defaults | Test added | Parameter visibility and partial-record restoration tests; CI pending. |
| AC-005 end-to-end GUI/NC/project round-trip | Test added | test_circular_contour_ui_toolpath_nc_and_project_roundtrip; CI pending. |
| AC-006 full tests and portable Windows workflow | Pending | Awaiting CI. |
| AC-007 no G2/G3 or machine-specific readiness | Preserved by scope | No arc code, compensation command or post readiness change. |

## Residual limitations

CAD profile recognition is not implemented. Internal contours assume a pre-existing entry hole/pocket. The stock bound is an axis-aligned rectangular envelope. Linearized G1 segments approximate the circle within the configured chord tolerance; there is no controller arc output or G41/G42 compensation. Neither the preview nor the generic NC file is machine-approved or a collision certificate.

**Convergence:** Pending targeted tests, full pytest, CodeQL and portable Windows build.
