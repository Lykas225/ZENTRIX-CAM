# Feature Specification: Limited FANUC G76 Turning Backplot

**Feature ID:** 017
**Status:** Implemented in code; final CI verification pending
**Created:** 2026-12-29

## Goal

Visualize only the generated two-block FANUC G76 external metric-threading preview emitted by ZENTRIX. Do not claim to reconstruct the controller's actual thread cycle.

## Supported input

- The explicit ZENTRIX comment (G76 INPUT UNIT n MM; RADIAL P/Q ASSUMPTION) must precede the first G76 block, allowing only comments or blank lines to be skipped.
- First block: G76 Pnn0060 Q minimum-radial-depth-integer R0.
- Second block: G76 X root-diameter Z end-Z R0 P total-radial-depth-integer Q first-radial-depth-integer F pitch.
- The first block's P encodes zero to nine finishing passes and a supported 60-degree thread form.
- P/Q values use the explicitly declared input increment: 0.0001, 0.001 or 0.01 mm, interpreted as radial increments by this restricted ZENTRIX format.
- The second block must reduce the programmed X diameter, advance along +Z and use a positive pitch.

## Functional requirements

- **FR-001:** Accept only a paired two-block G76 form and require the ZENTRIX input-unit comment before the pair.
- **FR-002:** Validate the Pnn0060 first-block format, Q minimum depth and R0.
- **FR-003:** Validate the second-block X/Z/R/P/Q/F addresses, integer P/Q fields, diameter reduction, positive axial advance and positive pitch.
- **FR-004:** Verify that the programmed radial depth represented by P matches the difference between the starting and target diameters within the declared input increment.
- **FR-005:** Display one radial entry from major radius to calculated root radius, followed by one axial root-diameter envelope.
- **FR-006:** Mark the G76 backplot as zero-time visualization; do not infer cycle time, pass sequence or a helical toolpath.
- **FR-007:** Reject incomplete or interleaved pairs, missing unit comments, unsupported units, malformed words and unrelated turning canned cycles.
- **FR-008:** Preserve X diameter-to-radius conversion and G54-relative Z translation.

## Acceptance criteria

1. A generated ZENTRIX two-block G76 program parses as a turning backplot.
2. The radial entry and axial root envelope are connected and use X/2.
3. The declared 0.0001 mm format retains sufficient output precision.
4. Missing unit comments, broken pairs, invalid P/Q, invalid X/Z and nonpositive pitch are rejected.
5. The GUI explicitly states that helix, phase, infeed sequence and cycle pull-out are not reconstructed.
6. Existing G00/G01, G75 and milling backplot behavior remains unchanged.
7. Full Linux pytest, CodeQL and Windows Portable CI pass on the final commit.

## Safety boundary

G76 syntax, P/Q interpretation and pull-out behavior depend on FANUC series/options and machine parameters. This implementation assumes the documented ZENTRIX radial P/Q convention and does not prove that the controller uses the same convention. It does not reconstruct thread flanks, helix, phase, lead-in, actual cutting passes or cycle pull-out. It does not model insert geometry, workholding, machine kinematics or collisions. The result is a visualization aid, not a controller simulator or NC safety approval.

## Verification status

Automated tests, CodeQL and Windows portable build must be recorded against the final commit before this feature can be marked verified. Physical machine prove-out is separate and is not implied by software CI.
