# Implementation Review: 3D Roughing Cutter-Footprint Guard

**Review date:** 2026-12-29  
**Implementation branch:** `main`  
**Implementation status:** Converged; software CI and portable Windows package passed on feadd6c.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 conservative tool radius includes half grid diagonal | Implemented | Existing radius calculation in `zentrix_cam/operations_3d.py` is preserved. |
| FR-002 fit check precedes filter allocation | Implemented | Stock XY dimensions are checked before integer filter radii and `_square_max_filter`. |
| FR-003 actionable rejection | Implemented | `ValueError` tells the user to select a smaller cutter or increase stock size. |
| FR-004 sampled-grid radius bound | Implemented | Defensive radius-to-axis-size check before the filter call. |
| FR-005 preview-only and NC blockers unchanged | Preserved by scope | No postprocessor, export, UI routing or readiness code is changed. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 oversized cutter rejected before filter function | Passed | `test_3d_roughing_rejects_oversized_cutter_before_filter_allocation`; full Linux run 52490043432 passed. |
| AC-002 fitting 18 mm cutter generates a path | Passed | `test_3d_roughing_accepts_large_cutter_that_fits_stock_envelope`; full Linux run 52490043432 passed. |
| AC-003 existing 3D and toolpath tests pass | Passed | Linux full pytest suite 52490043432: 779 tests passed on 03cc17b. |
| AC-004 full Windows portable workflow passes | Passed | Windows workflow 52490043430 passed CAM tests, Qt/VTK startup checks, PyInstaller, archive verification and packaged EXE smoke-test on 03cc17b. |
| AC-005 NC export remains blocked | Preserved by scope | No NC/export code is modified; existing regression suite must pass. |

## Root cause and residual limits

The filter padding radius was derived from any positive finite tool diameter. No stock-relative preflight existed, so a tool too large to fit could request excessive padded-array allocation before the planner rejected the lack of a usable path.

This fix bounds the footprint relative to the stock before allocation. It does not improve the sampled height-field approximation, create a swept-volume simulation, or make the preview suitable for NC export. Physical machine prove-out remains outside the scope of this feature.

**Convergence:** Software convergence complete on commit 03cc17b. Linux full pytest 52490043432 (779 passed), CodeQL 52490043485, and Windows portable workflow 52490043430 succeeded. Artifact 18132385905 (ZENTRIX_CAM_Windows11_Portable, 195,552,963 bytes) uploaded successfully. Physical machine prove-out remains outside this feature.
