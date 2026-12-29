# Feature Specification: Optional FreeCAD Portable IPT Bridge

**Feature ID:** 013  
**Status:** Experimental bridge implemented; Linux, CodeQL and Windows Portable CI passed on 2026-12-29; real FreeCAD/InventorLoader interoperability not yet validated  
**Date:** 2026-12-29

## Goal

Offer an optional external FreeCAD Portable conversion route for individual Inventor IPT part files, without bundling FreeCAD or the third-party InventorLoader add-on and without changing the existing Inventor COM route or other CAD formats.

## Requirements

- **FR-001:** Keep the existing Autodesk Inventor COM converter as the default when no FreeCAD bridge is configured.
- **FR-002:** Allow a user to select a GUI `FreeCAD.exe` and an already-installed InventorLoader add-on folder.
- **FR-003:** Validate the executable and required add-on files before saving configuration.
- **FR-004:** Store external executable/add-on paths in user-local QSettings; do not write those paths into shared `.zcam` project files.
- **FR-005:** When a complete FreeCAD configuration is present, use a separate FreeCAD process to import one `.ipt` part through InventorLoader's STEP conversion mode and export a temporary STEP file.
- **FR-006:** Execute the external importer only after explicit user configuration consent; record diagnostics and enforce a bounded timeout and output-size limit.
- **FR-007:** Convert the temporary STEP through the existing Open CASCADE path and keep existing geometry validation and millimeter normalization.
- **FR-008:** Continue using the existing Inventor COM route for `.iam` assemblies; the external InventorLoader path must reject IAM.
- **FR-009:** Do not bundle, vendor, modify or redistribute InventorLoader source or FreeCAD binaries.
- **FR-010:** Keep STEP, IGES and STL imports independent of FreeCAD and Inventor.
- **FR-011:** Surface failures clearly; do not silently fall back from a configured FreeCAD route to the Inventor COM route.

## Acceptance criteria

1. An absent FreeCAD configuration leaves existing IPT/IAM behavior unchanged.
2. A complete configured FreeCAD route is used for IPT only and is bounded by the configured timeout.
3. IAM cannot be passed to the FreeCAD bridge.
4. Missing executable/add-on files fail before launch with actionable diagnostics.
5. The helper generates a FreeCAD macro that explicitly selects the add-on's STEP import strategy and exports STEP.
6. QSettings paths are local to the user and are excluded from .zcam.
7. Existing CAD import and unit tests continue to pass.
8. Actual import of a representative IPT file in the user's selected FreeCAD Portable version remains a required manual interoperability test; CI mocks cannot certify that external application or add-on.

## Third-party and safety boundary

The external InventorLoader add-on is GPL-2.0 and is not part of this repository or the ZENTRIX portable archive. It must be obtained and installed by the user under its own license terms. The upstream add-on is older and documents IPT part support but not IAM assembly support. FreeCAD-version compatibility and the quality of each imported model remain unverified. The generated path is only a geometry-conversion route; it does not certify CAD integrity, CAM toolpaths, work offsets, collision checks or NC output.
