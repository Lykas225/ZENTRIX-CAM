# Feature 005 — Separate remaining-stock mesh after OD parting

## Status

Implementation and verification in progress. This feature improves the axisymmetric remaining-stock preview only. It does not create a CAD B-rep assembly, a physical workholding simulation, or parting NC output.

## User story

As a lathe programmer, I want the remaining-stock preview to show a real axial gap at a completed cutoff and display the remaining material on either side as separate mesh components, so that the preview does not visually bridge a cut that has passed through the centreline.

## Scope

- Insert exact axial cutoff-band boundaries into the sampled Z profile, including the immediately adjacent representable sample positions.
- Remove the full cross-section across the parting insert's axial band; do not retain a numerical centre core.
- Split remaining axial intervals into separate connected mesh shells.
- Expose the merged cutoff bands and mesh component count in the simulation result.
- Display the component count in the lathe UI.
- Support more than one cutoff band in a single ordered turning sequence.
- Respect the existing axial sample budget and reject resolutions that cannot represent the exact gap boundaries.

## Safety and fidelity limits

- The result is a collection of connected surface-mesh shells, not separate B-rep solids or a kinematically constrained assembly.
- Chuck, jaws, tailstock, subspindle, bar feeder, cutoff support, gravity, part movement, tool/holder swept volumes and machine kinematics are not modeled.
- A disconnected mesh component is not proof that the real part will remain safely held or be caught after cutoff.
- The parting operation remains excluded from the FANUC turning NC exporter. No cutoff G-code or M-code is generated.
- Mesh topology and volume estimates depend on an axisymmetric sampled profile; they are not a full solid stock-removal simulation.

## Acceptance criteria

1. A single valid parting band has zero cross-section in the sampled remaining-stock profile.
2. The axial grid contains exact band start/end samples and samples immediately outside each boundary.
3. A single internal cutoff produces two separate connected mesh shells.
4. Two separate internal cutoffs produce three separate connected mesh shells.
5. The result reports merged parting bands and the number of mesh components.
6. The UI displays the component count without implying B-rep or workholding fidelity.
7. The implementation respects `max_z_samples` and rejects a budget too small for exact cutoff boundaries.
8. Existing turning, grooving, threading, PCD, circular contour and project workflows remain intact.
9. Parting remains blocked from FANUC NC output.
