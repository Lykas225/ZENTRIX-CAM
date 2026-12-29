# Implementation Plan: Helical Entry for Circular Contours

## Approach

Reuse the existing circle linearization and depth-level calculation. Add entry_mode only to the circular-contour operation. For Helical mode, calculate the one-turn ramp length from the actual chordal polyline and reject any depth increment above 3°. Start the ramp at stock top, continue the helical sequence across depth levels without intermediate fixed-XY plunges, perform a full-depth lap at each level, then retract. Preserve the existing Vertical path by default.

## Code Changes

1. zentrix_cam/operations_2d.py
   - Make the shared 2.5D center-cutting check conditional while preserving its default.
   - Add the circular-contour entry mode, chordal slope preflight and continuous multi-level helix.
   - Account for the ramp and full-depth laps in the move budget.
2. zentrix_cam/cam_operations.py
   - Validate the persisted vertical/helix enum.
3. zentrix_cam/main.py
   - Add the UI combo, strategy-only visibility, capture, restore and dispatch.
4. Tests
   - Cover continuous ramp geometry, 3° checks, non-center-cutting tools, malformed modes, visibility, legacy restore and GUI/NC/project round-trip.
5. Documentation
   - State that the 3° rule is a software geometry limit and the actual cutter must be approved for ramping.

## Compatibility

No .zcam schema change. The new parameter is optional. When an older operation has no circular_contour_entry_mode, restore vertical; existing projects retain historical behavior.

## Validation

- Compile the CAM modules.
- Run targeted operations_2d, cam_operations, visibility and circular-contour end-to-end tests.
- Run the complete Linux pytest suite.
- Run CodeQL and the Windows Portable Build workflow, including GUI startup, ZIP verification and packaged EXE smoke-test.

## Risks and Mitigations

- A small compensated radius can produce a steep helix: compute chordal path length and reject slopes above 3°.
- Multiple levels must not insert a fixed-XY vertical plunge: keep the full helical sequence continuous until the final retract.
- The helical sequence adds more moves: include both revolutions for each level in the shared move budget.
- A generic end mill may not support ramping even at 3°: retain explicit warning and require independent tool data confirmation.
- Existing projects could change behavior if missing mode defaulted to Helix: default to Vertical.
- NC preview can interpolate XYZ simultaneously: preserve only the existing G1 subset and do not claim controller-specific validation.

## Deviations

The initial implementation test exposed an intermediate fixed-XY descent between helical levels. The sequence was corrected to remain continuous from stock top through all depth levels before the final retract.
