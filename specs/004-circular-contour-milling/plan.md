# Implementation Plan: 2D Circular Contour Milling

**Feature:** spec.md  
**Target branch:** main (continue the existing working branch)

## Repository Facts Inspected

- zentrix_cam/operations_2d.py already contains bounded 2.5D strategies, a chord-linearized circular pocket and a rounded-rectangle contour with software cutter offset.
- zentrix_cam/main.py owns the milling strategy selector, parameter form, dispatch, operation snapshot and restore.
- zentrix_cam/cam_operations.py owns stable operation strategy IDs and persistent parameter validation.
- The generic FANUC milling writer accepts only the existing linear G0/G1 subset and adds machine/operator warnings.
- Current NC export availability is controlled independently by machine type and post profile; the new strategy must not change those gates.

## Design

1. Add a dedicated circular contour generator to operations_2d.py, reusing _validate_common, _levels, _check_move_budget and _finish.
2. Compute the tool-centre radius from external/internal mode and check the corresponding stock envelope before path generation.
3. Compute a chord-error-derived segment count, apply a minimum of 24 and the existing global curve-segment ceiling, then generate a closed XY circle at each depth.
4. Add UI controls for profile diameter, external/internal mode and chord tolerance.
5. Add a stable operation record type and restore defaults; reuse linear G0/G1 NC output without introducing arc or cutter-compensation commands.

## Candidate Files

| Path | Change |
|---|---|
| zentrix_cam/operations_2d.py | Circular contour strategy and geometric validation |
| zentrix_cam/cam_operations.py | Strategy ID and persistent parameter bounds/enums |
| zentrix_cam/main.py | Strategy selector, controls, dispatch, capture/restore, visibility and NC note |
| tests/test_operations_2d.py | Geometry, offset, closure, bounds and invalid-input tests |
| tests/test_operation_parameter_visibility.py | Relevant-control visibility and partial-record defaults |
| tests/test_cam_operations.py | Operation-record round-trip and invalid-value checks |
| tests/test_end_to_end_workflow.py | GUI calculate, generic NC preview and project save/reopen |
| README_RU.md, docs/CAM_ARCHITECTURE.md | Current capability and roadmap |
| .specify/feature.json, specs/004-circular-contour-milling/* | Feature pointer, specification, plan, tasks and convergence review |

## Verification Plan

- python -m pytest -q tests/test_operations_2d.py tests/test_cam_operations.py tests/test_operation_parameter_visibility.py
- python -m pytest -q tests/test_end_to_end_workflow.py
- Full python -m pytest -q.
- Portable Windows workflow with Qt/VTK startup probes, PyInstaller, ZIP verification and executable startup smoke test.
- CodeQL security analysis.

The feature is complete only when the latest full test and Windows portable workflows pass. A green software build does not verify a machine.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Cutter offset or bounds are wrong | Assert exact external/internal centre-path radii and stock boundaries |
| Internal contour plunges into uncut material | Require a centre-cutting tool and state that a pre-existing entry cavity is required |
| Chord tolerance causes too many moves | Enforce per-circle segment ceiling and overall move budget |
| Old projects cannot restore the new operation | Add stable strategy ID and explicit parameter defaults |
| NC output is mistaken for machine-approved code | Keep linear G0/G1 preview and existing machine/post-profile gates |

## Definition of Done

- FR-001–FR-009 are implemented and covered by tests.
- External/internal path offset and closure are verified.
- UI visibility and operation record persistence pass.
- Generic NC remains linear and explicitly unverified.
- Full pytest, CodeQL and Windows portable workflow pass.
