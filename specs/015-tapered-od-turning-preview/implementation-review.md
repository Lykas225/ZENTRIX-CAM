# Implementation Review — tapered OD turning preview

**Review date:** 2026-12-29  
**Implementation commit:** 0b327c686f0f115357e83c750694fd109601c8fb  
**UI/persistence commit:** f14a9f8ce846f582650ac65761885cb9e5450e95  
**Open-face approach correction:** 7426dc78c2dd0865fe7dbca4cdd4bbee81d469ba  
**Initialization-order correction:** c29608a95fc6b27096a39033a958f83dc36ec88a  
**Status:** Implemented; automated verification pending.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 optional rear-face diameter | Implemented | Generator defaults rear diameter to front; straight path branch retained. |
| FR-002 endpoint stock-envelope validation | Implemented | Both endpoint radii checked against protected envelope and stock OD. |
| FR-003 bounded diagonal taper roughing passes | Implemented | Pass count is based on maximum radial depth at either end. |
| FR-004 optional taper finish pass | Implemented | Separate final pass with independent finishing feed. |
| FR-005 timing and approach/retract | Implemented | Diagonal cut length included; taper enters at open front face and retracts at open rear face. |
| FR-006 OD UI and persistence | Implemented | Rear-face field is OD-only, captured and restored. |
| FR-007 legacy straight behavior | Implemented | Missing rear value restores from front diameter. |
| FR-008 taper stock simulation | Implemented | Existing axisymmetric simulator interpolates X radius along Z; regression added. |
| FR-009 generic FANUC NC block | Preserved | Post remains axis-aligned only; regression asserts tapered path is rejected. |
| FR-010 existing safety blockers | Preserved by scope | No postprocessor permissions or readiness states changed. |

## Acceptance review

Geometry, simulation, persistence, UI and NC-rejection tests are present in the repository. CI results are pending.

## Residual limitations

The simulator remains an axisymmetric sampled approximation. Tapered OD NC export is not supported by the current generic FANUC turning post. Tool nose radius, orientation, compensation, toolholder, chuck, jaws, collision envelope and machine kinematics are not modeled.

**Convergence:** Pending CI.
