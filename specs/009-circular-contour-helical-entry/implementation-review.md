# Implementation Review — helical entry for circular contours

**Review date:** 2026-12-29  
**Implementation branch:** main  
**Status:** Implemented; final CI verification pending.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 vertical/helix modes and default | Implemented | generate_circular_contour_toolpath; default remains vertical. |
| FR-002 first helical turn from stock top | Implemented | Continuous linearized turn with interpolated Z. |
| FR-003 continuous levels, full-depth lap and final retract | Implemented | Helical path remains connected across depth levels; no intermediate retract or fixed-XY plunge. |
| FR-004 vertical center-cut requirement | Preserved | Existing vertical mode still uses the shared center-cutting gate. |
| FR-005 helix without axial cutting requirement and 3° cap | Implemented | Helical mode bypasses fixed-XY plunge gate and has a chordal slope preflight. |
| FR-006 actual polyline length and move budget | Implemented | Preflight uses segment chord length and budget includes ramp plus full-depth laps. |
| FR-007 UI and project persistence | Implemented | Entry combo, capture/restore, dispatch and legacy default to vertical. |
| FR-008 stock and path checks | Preserved | Existing envelope, chord, continuity and generic NC paths retained. |
| FR-009 NC readiness blockers | Preserved by scope | No postprocessor or readiness code changed. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 legacy vertical behavior | Test present | Existing center-cutting rejection and default path regression; CI pending. |
| AC-002 one-turn ramp and finish lap | Test present | Helix geometry regression; CI pending. |
| AC-003 chordal slope bound | Test present | Maximum segment angle assertion and over-steep rejection; CI pending. |
| AC-004 non-center-cutting helix | Test present | Helix operation test uses a non-center-cutting end mill and rejects fixed-XY plunges below stock top; CI pending. |
| AC-005 continuous depth sequence | Test present | Helical sequence continuity and no intermediate fixed-XY descent; CI pending. |
| AC-006 UI and .zcam persistence | Test present | Visibility, legacy restore and GUI project round-trip; CI pending. |
| AC-007 full CI | Pending | Awaiting Linux, CodeQL and Windows Portable workflows. |
| AC-008 no production post claims | Preserved by scope | No arcs, compensation or readiness state added. |

## Residual limitations

The 3° cap is a geometric software limit, not a cutter-manufacturer capability database. Tool ramping limits, material, fixture and spindle conditions remain external verification requirements. The helical path is a linearized preview and is not a continuous swept-volume simulation or machine-certified NC program.

**Convergence:** Pending CI.
