# Implementation Review — tapered OD turning preview

**Review date:** 2026-12-29  
**Implementation branch:** main  
**Status:** Specification and plan created; implementation pending.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 optional rear-face diameter and straight compatibility | Pending | Generator change and regression tests required. |
| FR-002 endpoint stock-envelope validation | Pending | Boundary tests required. |
| FR-003 bounded diagonal taper roughing passes | Pending | Generator and endpoint stepdown tests required. |
| FR-004 optional taper finish pass | Pending | Separate feed/allowance tests required. |
| FR-005 timing and approach/retract | Pending | Path continuity and rapid-envelope tests required. |
| FR-006 OD UI and persistence | Pending | Capture/restore/save/reopen tests required. |
| FR-007 legacy straight behavior | Pending | Old-record restore test required. |
| FR-008 taper stock simulation | Existing capability; integration pending | Simulator already interpolates X radius along Z for OD moves. |
| FR-009 generic FANUC NC block | Existing gate; regression pending | Current FANUC turning post accepts only separate X/Z moves. |
| FR-010 existing safety blockers | Preserved by scope | No postprocessor permissions or readiness states to be relaxed. |

## Residual limitations

The simulator remains an axisymmetric sampled approximation. Tapered OD NC export is not supported by the current generic FANUC turning post. Tool nose radius, orientation, compensation, toolholder, chuck, jaws, collision envelope and machine kinematics are not modeled.

**Convergence:** Pending implementation and CI.
