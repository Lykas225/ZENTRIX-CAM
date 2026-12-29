# Implementation Plan: Tapered OD Turning Preview

## Approach

Extend the existing OD roughing generator with an optional rear-face diameter. Calculate the material depth at both axial endpoints, choose a bounded pass count from the larger depth, and interpolate each pass between its front and rear radii. Preserve the current path exactly for equal endpoint diameters. Use the existing axisymmetric turning simulator for material removal.

## Code Changes

1. zentrix_cam/turning_operations.py
   - Add and validate target_diameter_rear_mm.
   - Generate linear taper passes with a bounded radial step at both endpoints.
   - Apply an optional finish allowance at both endpoints and calculate diagonal cut time.
2. zentrix_cam/main.py
   - Add the rear-face diameter spin control.
   - Show it only for OD, add it to machine-mode enable/disable controls, capture it, pass it to the generator and restore old records as straight turning.
3. zentrix_cam/cam_operations.py
   - Validate the new numeric operation field and restrict it to OD records.
4. Tests
   - Cover straight compatibility, taper geometry, per-end stepdown, finish allowance/feed, stock simulation, capture/restore, visibility and generic FANUC rejection.
5. Documentation
   - State that taper is preview-only and diagonal XZ NC export remains blocked.

## Compatibility

No .zcam schema change. The new parameter is optional. When an older OD operation has no rear diameter, the application restores the rear diameter from the front diameter, producing the previous straight profile.

## Validation

- Compile the changed CAM modules.
- Run targeted turning operation, simulation, UI, operation persistence and FANUC post tests.
- Run the full Linux suite and CodeQL.
- Run the Windows Portable Build workflow including GUI startup, ZIP verification and packaged executable smoke test.

## Risks and Mitigations

- An endpoint could cross the CAD envelope: validate both endpoint radii and rely on linear interpolation between them.
- One end could need more material removal: choose pass count from the maximum radial depth at either end.
- A finish allowance could exceed the material depth at one endpoint: reject before path generation.
- A tapered pass changes X and Z simultaneously: keep the current FANUC post's axis-aligned-only gate intact and test that it rejects the path.
- Older projects have only one diameter: restore the new rear value from the saved front value.
