# Feature 006 — Visible collision-check limitations

## Status

Implemented for visible collision-result reporting. Resource budgeting for 3D mesh checks is specified separately in Feature 018. This feature does not expand the collision geometry model or certify machine safety. It does not expand the collision geometry model or certify machine safety.

## User story

As a CAM programmer, I want the collision-check result to show both detected potential collisions and the assumptions/omissions of the simplified model, so that a clean result cannot be mistaken for a full machine-safety approval.

## Functional requirements

- **FR-001:** Show all collision-report warnings in the visible collision summary, for both clear and collision-found results.
- **FR-002:** When no issue is found, phrase the outcome as clear only within the entered simplified model.
- **FR-003:** A clear simplified result must use neutral styling, not an unconditional green success state.
- **FR-004:** Preserve red highlighting when potential collisions are found.
- **FR-005:** Keep the existing tooltip containing the complete warnings.
- **FR-006:** Keep the collision calculations, fixture definitions, tool-envelope geometry and NC gating unchanged.
- **FR-007:** Cover both clear and collision-found UI results with automated Qt tests.
- **FR-008:** When no fixture boxes are configured, explicitly warn that fixture collision checks were not performed; for milling, distinguish the remaining holder-versus-CAD-AABB check from a fixture check.

## Safety and fidelity limits

The turning fixture checker currently uses a conservative spherical tool envelope expressed through an expanded axis-aligned bounding box. It does not transform the real insert/holder by a machine-specific turret orientation. It does not model chuck jaws, turret body, tailstock/subspindle, workpiece deflection, stock removal, spindle synchronization, or machine kinematics. A collision-free result only means no issue was detected against the user-entered fixture boxes under the simplified envelope used by this check.

Imported 3D mesh checks remain sampled along moves. They are not a continuous swept-volume simulation.

## Acceptance criteria

1. A clear turning collision result displays the model limitations directly in the main result text.
2. A collision-found turning result displays issues and the same limitations.
3. Clear results no longer use green success styling that could imply machine safety approval.
4. Existing collision tooltips remain available.
5. Tests verify both clear and collision-found presentation.
6. No collision-check algorithm, postprocessor behavior, or NC export permission changes.\n7. Empty milling and turning fixture lists produce visible warnings that fixture collisions were not checked.
