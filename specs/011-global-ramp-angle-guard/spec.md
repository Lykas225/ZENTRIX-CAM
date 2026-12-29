# Feature Specification: Global 3-Axis Ramp-Angle Guard

**Feature ID:** 011  
**Status:** Implemented and CI-verified on 2026-12-29 (Linux run #77, CodeQL #254, Windows Portable #446)  
**Created:** 2026-12-29

## Problem

The neutral toolpath validator confirmed that simultaneous XYZ cutting moves descend in the correct direction, but did not independently verify their ramp slope. Some operation generators had their own ramp-angle checks while others could emit a steeper helical cut. A malformed or future-generated path could therefore reach the validation and generic NC-preview layer without a consistent slope guard.

## Goal

Apply a central 3° maximum slope check to every 3-axis linear cutting move that changes both XY and Z. Add a matching generator preflight for circular-pocket helical entry so invalid geometry is rejected before the path is generated.

## Functional Requirements

- **FR-001:** For every neutral cutting move that changes both XY and Z, calculate the descent angle from the linear move's horizontal XY length and vertical Z drop.
- **FR-002:** Reject any such move whose descent angle is greater than 3° (with a small floating-point tolerance).
- **FR-003:** Preserve pure vertical cutting moves as a separate case; the existing generator and tool checks remain responsible for center-cutting capability.
- **FR-004:** Preserve horizontal cutting moves, rapid-motion safety rules, stock-envelope checks, feed limits and path-continuity checks.
- **FR-005:** Before generating a circular-pocket helix, calculate the actual chordal polyline length from the segment count and helix radius, then reject any depth step with a ramp angle greater than 3°.
- **FR-006:** Include all additional helical start and orbit moves in the existing toolpath move budget.
- **FR-007:** Keep the UI label and documentation explicit about the 3° limit.
- **FR-008:** Preserve all existing machine-specific postprocessor and NC-readiness blockers.

## Acceptance Criteria

- **AC-001:** A generated linear XYZ cut at or below 3° passes the independent validator.
- **AC-002:** A linear XYZ cut above 3° is rejected by the validator.
- **AC-003:** A circular-pocket helix whose depth step exceeds 3° is rejected before path generation.
- **AC-004:** A circular-pocket helix at a shallower depth step remains connected and passes the validator.
- **AC-005:** Vertical-only plunges and horizontal cuts retain their existing handling.
- **AC-006:** The complete Linux suite, CodeQL and Windows portable build pass.

## Compatibility and Scope

No .zcam schema change. No new runtime dependency. Existing operations that use only vertical Z entry or horizontal cutting paths are unaffected. Some circular-pocket helical settings that previously generated a slope above 3° will now be rejected; users must reduce depth per pass or change the feature geometry.

## Safety Boundaries

The 3° figure is a software geometry ceiling, not a manufacturer-rated ramp-angle limit. Tool material, insert geometry, flute configuration, material, spindle, engagement, fixtures and machine setup require independent verification. The preview does not model continuous tool sweep or certify a CNC program.
