# Implementation Plan: Limited FANUC G75 Turning Backplot

1. Inspect the emitted two-block G75 form and the strict turning parser. Check: verify exact R block, X/P/F block and modal X/Z positioning.
2. Add pending-cycle state and strict block pairing. Check: an intervening NC command or incomplete pair is rejected.
3. Validate R, integer P, positive F and reducing nonnegative final diameter. Check: malformed inputs are rejected.
4. Add one radial envelope at fixed Z, convert X diameter to radius and update modal X. Check: repeated cycles plot at their separate Z positions.
5. Update turning UI label and warning text; keep G76 and the milling parser unchanged. Check: the preview discloses P/R non-simulation.
6. Add valid multi-position and malformed-pair regression tests. Check: all edge cases are covered.
7. Update Feature 012 notes, README, architecture and Feature 014 Spec Kit docs. Check: no claim of full cycle simulation.
8. Run targeted/full Linux pytest, CodeQL and Windows portable CI. Check: all gates pass before convergence.
