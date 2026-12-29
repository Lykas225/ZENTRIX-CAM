# Feature Specification: Limited FANUC G75 Turning Backplot

**Feature ID:** 014  
**Status:** Implemented; automated verification pending  
**Created:** 2026-12-29

## Goal

Visualize the exact two-block FANUC G75 grooving form emitted by ZENTRIX as one conservative radial envelope at each programmed Z position. Do not invent a peck-cycle expansion when the NC text does not fully establish the target controller's semantics.

## Supported input

- First block: `G75 R<retract>`
- Second block: `G75 X<final_diameter> P<integer_step> F<feed>`
- The program must have already positioned the tool at an explicit X diameter and Z coordinate using the supported G00/G01 subset.
- The next G75 block must immediately follow the R block (blank/comment lines are ignored).
- The generated format omits Q and Z from the second block.

## Functional requirements

- **FR-001:** Accept only the two-block G75 form above, with one G75 per block and no additional motion or M codes.
- **FR-002:** Require a known current X diameter and Z position before the first block.
- **FR-003:** Validate R in the positive supported post range (0, 10] mm; validate P as an integer from 1 to 999999999; validate F as a positive finite feed.
- **FR-004:** Require the final X diameter to be nonnegative and strictly smaller than the starting X diameter.
- **FR-005:** Add one radial linear cutting envelope from starting X/2 to final X/2 at the current Z; update modal X for following rapid movements and allow repeated positions.
- **FR-006:** Add a visible warning that P peck increments and R retracts are not expanded or simulated.
- **FR-007:** Keep G76 and other turning canned cycles unsupported; leave the milling parser unchanged.
- **FR-008:** Continue applying G54 translation and the explicit turning backplot label.

## Acceptance criteria

1. A two-position ZENTRIX-style G75 program creates two separate fixed-Z radial envelopes with diameter X divided by two.
2. The P/F values and the starting/final diameters are validated.
3. An unpaired R block, missing R block, noninteger P, nonpositive R/F, negative or non-reducing X, extra addresses and a G76 block are rejected.
4. The UI text explicitly identifies the radial-envelope display and its simulation limitations.
5. Existing milling and G00/G01 turning backplot tests continue to pass.
6. Full Linux pytest, CodeQL and Windows portable CI pass.

## Safety boundaries

This is not a G75 cycle interpreter. It draws one radial envelope only. It does not simulate peck depth, chip breaking, return amount, dwell, approach/retract clearances, insert width, tool nose radius, holder, chuck, jaws or machine kinematics. G75 syntax and the meaning of P/R can vary by FANUC series and options; this parser supports only the exact generated two-block form. G76 remains rejected. The result is not a controller simulation or NC safety approval.
