# Implementation Plan: Global 3-Axis Ramp-Angle Guard

1. Inspect neutral toolpath validation and all currently supported ramp/helix generators. Check: identify simultaneous XY/Z cut-move handling and current generator-specific limits.
2. Add a 3° limit in the shared toolpath validator. Check: shallow ramp accepted, over-steep ramp rejected, vertical-only and horizontal moves unchanged.
3. Add a chordal-length slope preflight to circular-pocket helical entry. Check: over-steep depth step rejected before creating moves.
4. Correct helical move-budget accounting and update the circular-pocket UI label. Check: additional entry and orbit segments are counted.
5. Add generator and validator regression tests. Check: safe and unsafe examples are both covered.
6. Update user/architecture documentation and Spec Kit evidence. Check: 3° is described as a software guard, not a tool capability approval.
7. Run the full Linux suite, CodeQL and Windows portable workflow. Check: all CI gates pass before convergence.
