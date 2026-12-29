# Feature Specification: Tapered OD Turning Preview

**Feature ID:** 015  
**Status:** Planned; implementation and CI verification pending  
**Created:** 2026-12-29

## Problem

The existing multi-pass OD roughing preview produces only straight cylindrical profiles with a constant diameter along Z. The turning stock simulator already supports linearly interpolated XZ cutting moves, but the operation generator and UI do not expose a controlled tapered OD profile.

## Goal

Add a two-endpoint tapered OD roughing preview. The user defines the finished diameter at the front and rear faces of the stock. Roughing passes follow parallel linear taper profiles, and an optional final pass uses a separate finishing feed.

## User Scenarios

1. A user enters the front-face and rear-face finished diameters for an OD operation.
2. The generator creates connected multi-pass profiles parallel to the final cone, with a radial depth increment bounded by the configured maximum at both ends.
3. An optional radial finishing allowance is retained at both endpoints and removed by a separate final taper pass at its own feed.
4. The axisymmetric stock simulation displays the resulting linear taper along the full stock length.
5. Saving and reopening a .zcam project preserves both diameters. Legacy operations without a rear diameter reopen as straight turning, with rear diameter equal to front diameter.
6. The generic FANUC turning post rejects diagonal XZ cutting moves. The new tapered path remains preview-only until a separately verified machine-specific post supports it.

## Functional Requirements

- **FR-001:** Add optional target_diameter_rear_mm to the OD roughing generator. When omitted, it must equal target_diameter_mm, preserving the existing straight-turning path.
- **FR-002:** Validate both endpoint diameters as finite positive values smaller than the stock diameter and not below the protected CAD envelope.
- **FR-003:** Generate each roughing pass as one continuous diagonal XZ cut from the front-face pass radius to the rear-face pass radius. Pass count must ensure that the radial depth at either endpoint does not exceed radial_depth_per_pass_mm.
- **FR-004:** Apply the finish allowance radially at both endpoints and generate a separate final diagonal pass at the configured finishing feed when the allowance is positive.
- **FR-005:** Include diagonal cut length in estimated time and keep every rapid approach/retract outside the stock envelope or beyond an open stock face.
- **FR-006:** Expose the rear-face diameter in the OD UI only; capture, validate, save, restore and duplicate it with the operation.
- **FR-007:** Restore old saved OD operations without the rear-face parameter as straight turning by copying the front-face diameter.
- **FR-008:** Reuse the current axisymmetric turning simulator to display the tapered result and add end-to-end regression coverage.
- **FR-009:** Keep tapered OD NC export blocked by the current generic FANUC turning post, which only accepts separate axis-aligned X or Z moves.
- **FR-010:** Preserve all existing machine-specific postprocessor, workholding, collision, and NC-readiness blockers.

## Non-Functional Requirements

- **NFR-001:** No .zcam schema migration or new runtime dependency.
- **NFR-002:** All dimensions remain in millimetres.
- **NFR-003:** The straight OD operation output must remain unchanged when front and rear diameters are equal.
- **NFR-004:** Add valid, invalid, boundary, persistence, simulation and NC-blocking tests.

## Acceptance Criteria

- **AC-001:** Equal front/rear diameters reproduce a straight OD toolpath.
- **AC-002:** Differing endpoint diameters produce connected diagonal XZ passes parallel to the final taper.
- **AC-003:** The maximum radial depth per pass is respected independently at both ends.
- **AC-004:** The optional finish allowance is applied at both ends and the finish feed is used only on the separate finishing pass.
- **AC-005:** The axisymmetric stock simulation shows the expected front, middle and rear radii.
- **AC-006:** The UI shows the rear-face diameter only for OD and preserves it in operation/project save/reopen; legacy projects remain straight.
- **AC-007:** The existing generic FANUC turning post rejects the tapered diagonal path rather than emitting unsupported output.
- **AC-008:** Full Linux tests, CodeQL, Windows startup checks, portable archive verification and packaged EXE smoke-test pass.

## Safety Boundaries

This is a geometry preview, not a complete turning CAM strategy. Insert nose radius, tool orientation, nose-radius compensation, toolholder, turret, chuck, jaws, live tooling, machine kinematics and continuous collision envelopes are not modelled. The generic FANUC turning post does not support diagonal OD cuts and must continue to reject them. No machine-ready NC output is introduced.
