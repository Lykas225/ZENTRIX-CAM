# Feature 003 — OD parting preview

## Status

Implementation in progress. This feature adds an experimental geometric preview only. It does not add a parting postprocessor or authorize NC output.

## User story

As a lathe programmer, I want to position a cutoff tool from the front face, select a real PARTING insert with a known cutting width, and preview the radial cutoff passes and approximate remaining-stock profile before deciding whether the setup is suitable.

## Scope

- Add a dedicated PARTING insert shape and a generic 2.0 mm reference preset that is clearly labelled as a preview preset, not a manufacturer-qualified tool.
- Require a positive stored cutting width for PARTING tools.
- Let the user enter the axial distance from the CAD model's front face to the near edge of the cutoff band.
- Use the selected PARTING insert width as the band width; do not ask for a second, conflicting width.
- Generate radial plunge passes from the cylinder OD to the spindle centreline in bounded increments.
- Save and restore the strategy and its axial position and insert width in operation records.
- Update the axisymmetric remaining-stock preview to show the cutoff band.
- Explicitly exclude this operation from FANUC NC export.

## Safety and fidelity limits

- Only cylindrical lathe stock is supported.
- The preview checks the cutoff band's axial limits, tool width, feed/rpm limits and maximum radial pass count.
- The axisymmetric simulator leaves a 0.2 µm numerical core in the cutoff band to keep the surface mesh non-degenerate. The two sides are not represented as separate bodies.
- Holder geometry, insert side-clearance, workpiece support, chuck, jaws, tailstock, chip evacuation and machine kinematics are not modelled.
- No G-code is generated for parting. Do not infer G75/G76 compatibility or introduce M-codes for cutoff.
- The generic PARTING preset is a UI/validation fixture only. Users must configure a verified insert and holder before using the preview to evaluate a real setup.

## Acceptance criteria

1. A PARTING insert is represented in the tool library and its width is required and serializable.
2. The preview rejects non-cylindrical stock, non-finite parameters, invalid RPM/feed, non-positive width or pass depth, and a cutoff band outside the CAD model's axial length.
3. The preview path is connected, consists of radial moves at one axial centre, and reaches the spindle centreline in a bounded number of passes.
4. The operation record survives normalization, duplication, save/open, and parameter restoration.
5. The axisymmetric remaining-stock preview removes material only inside the specified axial band and documents that the detached part is not modelled separately.
6. The FANUC turning export path rejects `turning_parting`.
7. Tests cover path geometry, invalid parameters, tool-width validation, operation persistence, UI capture/restore, and simulation.
