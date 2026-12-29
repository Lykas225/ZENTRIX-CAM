# Feature Specification: 2D Circular Contour Milling

**Feature ID:** 004  
**Status:** Implemented; Linux, CodeQL and Windows portable CI verified on 2026-12-29  
**Created:** 2026-12-29

## Problem and User Value

ZENTRIX CAM supports rectangular and circular pockets plus external/internal rounded-rectangle contour previews, but it does not provide a dedicated circular boundary-contour operation. CNC programmers need to define a circular part/profile boundary and generate a bounded, cutter-compensated preview without relying on automatic CAD recognition.

## Goal

Add a manual-dimension 2.5D circular contour strategy for external and internal profiles. Offset the tool centre by the physical cutter radius, linearize the circle using a configurable chord tolerance, expose it in the milling UI, and persist the full operation in the CAM project.

## User Scenarios

1. A user defines an external circular profile diameter and centre. ZENTRIX offsets the centre path outward by the cutter radius and checks that the full cutter envelope is inside the stock bounds.
2. A user defines an internal circular profile diameter and centre. ZENTRIX offsets the centre path inward, rejects a hole no larger than the cutter, and warns that entry clearance must already exist.
3. A user sets a chord tolerance and receives a finite, bounded, closed linear toolpath with a safe-Z retract at each depth.
4. A user saves, reopens, duplicates and reorders the operation. Its profile mode, diameter, tolerance, centre, depth and selected tool remain intact.
5. A user generates the generic FANUC milling preview. It emits only the existing linear G0/G1 subset and remains explicitly unverified for a physical machine.

## Functional Requirements

- **FR-001:** Add a circular_contour milling strategy with external and internal modes.
- **FR-002:** Offset the external tool-centre path to part_radius + tool_radius and the internal path to part_radius − tool_radius.
- **FR-003:** Reject non-finite/boolean inputs, unsupported mode, non-positive diameter/tolerance, internal diameter not larger than the tool, and out-of-stock geometry.
- **FR-004:** Require the complete external cutter envelope to fit within the rectangular stock bounds; require the internal part-profile bounds to fit within stock.
- **FR-005:** Linearize the full circle under a configurable chord tolerance with an explicit segment ceiling and toolpath-move budget.
- **FR-006:** Generate connected depth passes with vertical entry only for a centre-cutting end mill and safe-Z retracts.
- **FR-007:** Expose the operation in the milling strategy UI, show only relevant controls, and persist/restore its values in .zcam.
- **FR-008:** Preserve generic FANUC G0/G1 output behaviour; do not introduce G2/G3, G41/G42 or machine-specific claims.
- **FR-009:** Keep Mill/Turn NC gates and all existing machine-specific post restrictions unchanged.

## Non-Functional Requirements

- **NFR-001:** No new runtime dependency.
- **NFR-002:** Reuse the existing 2.5D validation, depth-level and toolpath result patterns.
- **NFR-003:** Keep curve segments and total moves explicitly bounded.
- **NFR-004:** Provide automated model, persistence and GUI/workflow regression coverage.

## Acceptance Criteria

- **AC-001:** External circular profile is offset outward by the cutter radius and returns to its start point on every pass.
- **AC-002:** Internal circular profile is offset inward by the cutter radius and rejects an undersized hole.
- **AC-003:** Too-fine tolerance, excessive segment count, invalid values and out-of-stock geometry are rejected with actionable errors.
- **AC-004:** UI only shows circular-contour controls for the selected strategy and restores them from an operation record.
- **AC-005:** An end-to-end GUI test creates, validates, previews, exports through the generic linear NC writer and saves/reopens the operation record.
- **AC-006:** Full pytest and Windows portable workflow pass.
- **AC-007:** No G2/G3, tool-radius compensation commands or machine-specific export readiness are introduced.

## Scope Boundaries

**In scope:** external/internal 2D circular boundary contours, manual diameter/centre, software tool offset, chord-tolerance linearization, UI, project operation persistence, generic G0/G1 preview and tests.

**Out of scope:** CAD boundary recognition, pockets/entry-hole creation, helix entry, G2/G3 arc output, G41/G42 compensation, 3D contours, fixtures or full machine kinematics simulation, production post approval.

## Safety and Assumptions

- The operation assumes a centre-cutting end mill for its vertical entry.
- An internal profile assumes a pre-existing entry hole/pocket that provides entry clearance; this strategy does not create it.
- External tool-envelope bounds use the full cutter radius and rectangular stock envelope.
- The generic NC writer is a limited preview. Passing tests is not machine verification, collision certification or permission to run the output.
