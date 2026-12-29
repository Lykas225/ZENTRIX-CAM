# Feature Specification: Helical Entry for Circular Contours

**Feature ID:** 009  
**Status:** Implemented; automated CI passed on 2026-12-29. Machine-specific validation remains separate.  
**Created:** 2026-12-29

## Problem and User Value

The external and internal circular-contour preview previously used a vertical plunge at the start of every depth level. This required a center-cutting end mill even where the compensated circular path could provide a continuous ramp. An optional helical entry can descend around the contour while keeping the tool in a connected path.

## Goal

Add a guarded continuous helical entry to external and internal circular-contour previews. Preserve the existing vertical mode as the default and preserve behavior for older .zcam projects.

## User Scenarios

1. A user selects Helical entry for an external or internal circular contour and receives one full revolution for each depth increment.
2. The first helical turn starts at the stock-top plane and interpolates Z to the first level.
3. Subsequent turns continue from the preceding level without a fixed-XY vertical plunge or retract between depth levels.
4. Each ramp is followed by a separate closed full-depth contour lap; the tool retracts only after the final lap.
5. The generated chordal ramp angle is checked and any depth increment exceeding 3° is rejected before moves are generated.
6. A non-center-cutting end mill can be previewed in Helical mode because the path does not plunge below stock top at a fixed XY position. The actual cutter must still be approved for ramping by its manufacturer.
7. Save/reopen preserves the selected mode. Older records without the field continue to use Vertical mode.
8. Generic FANUC output continues to use only existing linear G0/G1 moves and all existing machine-specific NC restrictions remain unchanged.

## Functional Requirements

- **FR-001:** Add entry_mode values vertical and helix to the circular-contour generator; default to vertical.
- **FR-002:** For Helical mode, move to the compensated circle start at safe Z, reach stock top once, and generate one complete revolution with Z interpolated from the previous depth plane to the current plane.
- **FR-003:** Continue the helical sequence across successive depth levels without an intermediate vertical plunge or retract, then make one separate full-depth lap at each level and retract after the final lap.
- **FR-004:** Preserve the existing vertical entry path and the center-cutting requirement for Vertical mode.
- **FR-005:** Do not require center-cutting capability for Helical mode, but reject any depth increment whose actual chordal ramp slope exceeds 3°.
- **FR-006:** Compute ramp slope from the actual linearized polyline length and include all extra ramp and finish moves in the existing operation move budget.
- **FR-007:** Expose the mode in the circular-contour UI, persist it in operation records and .zcam, and restore a missing legacy value as vertical.
- **FR-008:** Preserve stock-envelope checks, chord-tolerance segment limits, move continuity, and generic linear G0/G1 behavior.
- **FR-009:** Preserve all existing machine-specific postprocessor and NC-readiness blockers.

## Non-Functional Requirements

- **NFR-001:** No new runtime dependency or .zcam schema migration.
- **NFR-002:** Keep all internal dimensions in millimeters.
- **NFR-003:** Keep generated moves connected and bounded by the existing toolpath move budget.
- **NFR-004:** Add core geometry, operation-record, UI visibility, legacy restore and end-to-end regression coverage.

## Acceptance Criteria

- **AC-001:** Vertical entry remains the default, retains its previous plunge/retract sequence, and rejects a tool without confirmed axial cutting capability.
- **AC-002:** Helical entry produces one complete Z-interpolated orbit and one full-depth contour lap at each depth increment.
- **AC-003:** The maximum generated chord-segment ramp angle is at most 3°; a steeper case is rejected.
- **AC-004:** Helical mode accepts a non-center-cutting end mill without any fixed-XY cut move below stock top.
- **AC-005:** The helical sequence remains continuous across depth levels and retracts only after the final full-depth lap.
- **AC-006:** UI visibility and operation save/reopen preserve the chosen mode; missing legacy values restore as Vertical.
- **AC-007:** Full pytest, CodeQL, Windows startup probes, portable ZIP verification and packaged EXE smoke-test pass.
- **AC-008:** No G2/G3, G41/G42, machine-specific output approval or NC-readiness state is introduced.

## Scope Boundaries

**In scope:** external and internal circular-contour helical entry, bounded chordal ramp, full-depth contour lap, UI selection, operation persistence and tests.

**Out of scope:** arbitrary lead-in paths, automatic entry-region search, CAD contour recognition, helix entry for other strategies, controller arc output, a tool-specific ramp database, continuous swept-volume simulation and production post certification.

## Safety and Assumptions

- Internal contours still require a pre-existing hole/cavity; this strategy does not create an entry pocket.
- The 3° limit is a software geometry guard, not a manufacturer's approved ramp-angle rating.
- Verify cutter ramping capability, material, engagement, fixtures and machine setup using the exact tool and machine documentation.
- The path remains a linearized preview and is not a continuous swept-volume simulation or a machine-certified NC program.
