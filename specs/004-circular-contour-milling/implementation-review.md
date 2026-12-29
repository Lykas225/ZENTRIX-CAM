# Implementation Review: 2D Circular Contour Milling

**Review date:** 2026-12-29  
**Implementation commit:** `03cc17b87f39377a90175bb027669f870c228e84`  
**Implementation status:** Converged; software tests, CodeQL and Windows portable CI passed.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 external/internal circular strategy | Passed | Strategy selector and `generate_circular_contour_toolpath`; Linux full suite 52490043432 passed. |
| FR-002 software cutter offset | Passed | External radius = part + tool; internal radius = part − tool; radius assertions passed. |
| FR-003 invalid inputs rejected | Passed | Boolean/non-finite, mode, diameter and tolerance regressions passed. |
| FR-004 stock envelope checked | Passed | Full external cutter envelope and internal part bounds checked before moves are built; tests passed. |
| FR-005 chord and move budgets bounded | Passed | Chord-error segment count, max segments and total move budget; tests passed. |
| FR-006 connected depth passes and safe retract | Passed | Closed XY path at every depth and safe-Z retract; centre-cutting tool required. |
| FR-007 UI and project persistence | Passed | UI controls, capture/restore, operation record and end-to-end round-trip tests passed. |
| FR-008 generic linear NC only | Preserved | Existing generic G0/G1 writer consumes the neutral path; no arcs/compensation introduced. |
| FR-009 machine-specific gates unchanged | Preserved by scope | No post profile or Mill/Turn readiness code changed. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 external offset and closed path | Passed | `test_external_circular_contour_offsets_cutter_outward_and_closes`; full Linux run 52490043432 passed. |
| AC-002 internal offset and small-hole rejection | Passed | `test_internal_circular_contour_offsets_cutter_inward`, undersize case; full Linux run 52490043432 passed. |
| AC-003 invalid inputs, tolerance, segments and stock bounds | Passed | Focused parameter and envelope tests included in full Linux run 52490043432. |
| AC-004 UI only displays relevant controls and restores defaults | Passed | Parameter-visibility and operation-restoration tests included in full Linux run 52490043432. |
| AC-005 end-to-end GUI/NC/project round-trip | Passed | `test_circular_contour_ui_toolpath_nc_and_project_roundtrip`; full Linux run 52490043432 passed. |
| AC-006 full tests and portable Windows workflow | Passed | Linux 779 tests, CodeQL #235, Windows Portable #427. |
| AC-007 no G2/G3 or machine-specific readiness | Preserved by scope | No arc code, compensation command or post readiness change introduced. |

## Residual limitations

CAD profile recognition is not implemented. Internal contours assume a pre-existing entry hole/pocket. The stock bound is an axis-aligned rectangular envelope. Linearized G1 segments approximate the circle within the configured chord tolerance; there is no controller arc output or G41/G42 compensation. Neither the preview nor the generic NC file is machine-approved or a collision certificate.

## CI evidence

- **Linux full suite:** run [52490043432](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043432), **779 passed**.
- **CodeQL:** run [52490043485](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043485), passed.
- **Windows Portable:** run [52490043430](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043430), passed CAM core tests, Qt/VTK startup checks, PyInstaller, ZIP verification and packaged EXE smoke-test.
- **Artifact:** `ZENTRIX_CAM_Windows11_Portable`, ID `18132385905`, 195,552,963 bytes; retained until 2027-01-28.
- **Verified implementation commit:** `03cc17b87f39377a90175bb027669f870c228e84`.

**Convergence:** All software acceptance checks passed. They verify the bounded preview, GUI/persistence integration and package launch, not controller-specific code or machining safety. The generic NC preview is not approved for a real machine.
