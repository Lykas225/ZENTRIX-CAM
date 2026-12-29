# Implementation Plan: 3D Roughing Cutter-Footprint Guard

**Feature:** `spec.md`  
**Target branch:** `main` (continue the existing working branch)

## Repository Facts Inspected

- `zentrix_cam/operations_3d.py` samples a discrete top-height field and expands the tool footprint through `_square_max_filter`.
- The filter allocates a padded NumPy array whose dimensions depend directly on the calculated tool radius in grid cells.
- `ToolDefinition.validate()` verifies that the diameter is finite and positive, but deliberately has no stock-relative size limit.
- `tests/test_operations_3d.py` already contains preview-path, geometry, parameter, and tool-kind regression tests.
- The operation is documented as preview-only; the generic FANUC and Autodesk NC paths remain blocked.

## Design

After the bounded height field has been sampled, calculate the existing conservative radius:
`tool.diameter_mm / 2 + hypot(dx, dy) / 2`.

Before deriving integer filter radii or calling `_square_max_filter`:
1. Compare twice that radius with each stock XY dimension.
2. Reject if the footprint cannot fit inside either dimension.
3. Derive the integer radii only after the fit check.
4. Reject defensively if a radius reaches the size of its corresponding sampled axis.

No global tool-library rules, toolpath geometry, feed values, or NC gating are changed.

## Candidate Files

| Path | Change |
|---|---|
| `zentrix_cam/operations_3d.py` | Add fail-fast XY footprint and grid-radius validation |
| `tests/test_operations_3d.py` | Add oversized-cutter no-allocation test and large-valid-cutter regression |
| `.specify/feature.json` | Point to Feature 002 while it is active |
| `specs/002-3d-roughing-footprint-guard/spec.md` | Record user value, requirements and safety boundary |
| `specs/002-3d-roughing-footprint-guard/plan.md` | Record design, risks and verification |
| `specs/002-3d-roughing-footprint-guard/tasks.md` | Track implementation and convergence |
| `specs/002-3d-roughing-footprint-guard/implementation-review.md` | Record CI evidence and remaining limits |

## Verification Plan

Run the following on the existing `main` branch through the repository's Windows Actions workflow:

- `python -m pytest -q tests/test_operations_3d.py`
- `python -m pytest -q`
- Existing Windows GUI startup probes.
- PyInstaller portable package build, archive verification and packaged EXE startup smoke test.

The workflow currently runs the full pytest suite and Windows packaging on pushes to `main`. Do not claim completion until the resulting workflow is successful.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A large but valid cutter is rejected | Add a regression test for an 18 mm cutter on the 20 mm stock fixture, with grid sampling allowance included |
| Filter allocation still occurs for an invalid footprint | Monkeypatch the filter in the oversized-cutter test and fail if it is invoked |
| Existing valid paths change | Leave the height field, filter implementation and path generation unchanged |
| Preview is mistaken for machine-approved NC | Preserve existing preview warning and NC-export blockers |

## Definition of Done

- FR-001–FR-005 are implemented.
- Both new regression tests pass.
- Existing 3D tests and the full pytest suite pass in CI.
- Windows portable package and startup checks pass.
- The final review distinguishes software CI evidence from physical-machine verification.
