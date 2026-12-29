# Feature Specification: Doosan Turning Profile Reference

**Feature ID:** 010  
**Status:** Metadata implementation and automated verification complete; execution remains blocked  
**Date:** 2026-12-29

## Goal

Identify the Autodesk DN Solutions (Doosan) standalone Turning post separately from the Doosan VMC and Doosan Mill/Turn profiles, record the verified public card ID and property guidance, and keep unverified card fields and machine compatibility explicit.

## Functional requirements

- **FR-001:** The standalone Doosan Turning profile remains machine type `lathe` and supports the `turning` operation family only.
- **FR-002:** The Autodesk card identifier is `doosan_turning` and the profile source URL resolves from that identifier.
- **FR-003:** Record the documented FANUC mode property values A/B/C and turret mapping: 0 positional turret; 101/102 QCTP on X-/X+; 103/104 gang tooling on X-/X+.
- **FR-004:** Leave post version, minimum engine revision and output extension unknown until the direct Autodesk card metadata is confirmed.
- **FR-005:** Keep `status=metadata_only`, `engine_execution_supported=false`, and `production_ready=false`.
- **FR-006:** Keep Doosan VMC, standalone Turning and Mill/Turn profiles separate. Do not mix their post engine routes or operation categories.

## Acceptance criteria

1. A direct Autodesk Turning card URL is stored against the Doosan Turning profile.
2. Version, engine minimum and extension remain null/unset rather than guessed.
3. Tests verify standalone lathe classification, supported operation family, source URL and metadata-only execution status.
4. Documentation distinguishes the three Doosan post categories and describes the turret/mode selectors.
5. Existing VMC execution and Mill/Turn NC blockers are unchanged.

## Safety boundary

The public post description is generic. It does not validate any specific Doosan model, FANUC control revision, turret, spindle, workholding, machine options or M-code behavior. No NC execution path is enabled by this feature.
