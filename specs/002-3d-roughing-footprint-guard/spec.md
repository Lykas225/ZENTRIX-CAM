# Feature Specification: 3D Roughing Cutter-Footprint Guard

**Feature ID:** 002  
**Status:** Implemented; automated verification pending  
**Created:** 2026-12-29

## Problem and User Value

The preview-only 3D Z-level planner builds a square-neighbourhood maximum filter from the tool radius and the sampled grid spacing. Custom tool validation accepts any positive finite diameter. A tool much larger than the stock can therefore produce enormous padding dimensions in `numpy.pad` before the planner has a chance to discover that no valid cutter path can fit inside the stock.

The user needs invalid cutter/stock combinations to fail quickly with a clear message instead of risking excessive memory allocation or process termination.

## Goal

Reject a cutter footprint that cannot fit inside the rectangular stock's XY envelope before calculating the square-filter footprint or allocating its padded arrays. Preserve all currently valid preview paths and keep the operation preview-only.

## User Scenarios

1. A user selects or defines an unusually large end mill and requests 3D roughing. The planner reports that the conservative cutter envelope does not fit the stock and does not allocate the footprint filter.
2. A user selects a large cutter that still fits inside the stock envelope. The preview planner continues to generate its path.
3. Existing 3D roughing, general toolpath validation, and NC-export safety gates continue to behave unchanged.

## Functional Requirements

- **FR-001:** Calculate the planner's existing conservative XY cutter radius using the physical tool radius plus half the sampled grid-cell diagonal.
- **FR-002:** Before computing filter radii or allocating a padded filter array, require twice the conservative radius to be smaller than both stock XY dimensions.
- **FR-003:** Reject a footprint that cannot fit with a clear actionable validation error.
- **FR-004:** Add a defensive check that calculated filter radii remain smaller than the corresponding sampled grid dimensions.
- **FR-005:** Preserve preview-only status and all existing FANUC/Autodesk NC export blockers.

## Non-Functional Requirements

- **NFR-001:** Do not add a runtime dependency.
- **NFR-002:** Keep the existing default grid and move limits.
- **NFR-003:** Run the targeted 3D roughing tests and the complete pytest suite in CI.
- **NFR-004:** Preserve existing valid 3D roughing paths.

## Acceptance Criteria

- **AC-001:** A 10,000 mm cutter against the existing small stock fixture is rejected before the square-filter function is called.
- **AC-002:** An 18 mm cutter that fits the fixture's conservative XY envelope still produces a non-empty preview path.
- **AC-003:** Existing 3D roughing and toolpath-validation tests continue to pass.
- **AC-004:** The portable Windows workflow passes all pytest tests, Windows startup probes, packaged build, archive verification, and startup smoke test.
- **AC-005:** No new path enables FANUC or Autodesk NC export for the 3D roughing preview.

## Scope Boundaries

**In scope:** XY footprint preflight validation; defensive filter-radius bounds; focused tests and convergence evidence.

**Out of scope:** Replacing the sampled height field, changing the roughing strategy, adding 3D finishing, changing tool definitions globally, enabling NC export, or claiming machine-ready toolpaths.

## Safety and Assumptions

The existing square filter is deliberately conservative and can leave extra material near stock edges. This change only prevents a cutter footprint that cannot fit inside the stock from causing wasteful filter allocation. A passing software test does not establish cutting data, machine compatibility, collision-free motion, or production readiness.
