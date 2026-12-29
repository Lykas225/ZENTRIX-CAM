# Feature Specification: CAD Unit Normalization

**Feature ID:** 008  
**Status:** Implemented and CI-verified on 2026-12-29 (commit `033f234`).  
**Created:** 2026-12-29

## Problem

The STEP and IGES readers in Open CASCADE normalize imported geometry to the configured system length unit (millimeters in ZENTRIX CAM). Inventor IPT/IAM files are exported to temporary STEP before import and therefore use the same normalization path. Applying the user's separate inch multiplier after this import scales those models a second time and can produce a 25.4x dimension error.

STL has no reliable embedded length-unit declaration and still requires an explicit mm/inch choice.

## Requirements

- **FR-001:** STEP/STP and IGES/IGS imports must retain the millimeter coordinates produced by Open CASCADE without an additional user scale.
- **FR-002:** Inventor IPT/IAM imports must also avoid additional scaling after STEP conversion.
- **FR-003:** STL imports must preserve the explicit user-selected mm/inch scale.
- **FR-004:** The same unit policy must apply to imported 3D fixture/obstacle meshes.
- **FR-005:** Older .zcam projects with an obsolete extra scale stored for STEP/IGES/Inventor obstacles must reopen at the normalized millimeter scale.
- **FR-006:** The UI must explain that the unit selector applies only to STL.
- **FR-007:** Add real STEP and IGES tests proving that inch-source files import with their original physical extents represented in millimeters.

## Safety boundary

This change fixes unit conversion only. It does not certify CAD geometry, stock alignment, WCS placement, toolpaths, collision checks, postprocessors, or NC output.
