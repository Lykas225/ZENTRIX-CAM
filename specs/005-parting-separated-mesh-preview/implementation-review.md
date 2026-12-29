# Implementation review — separate remaining-stock mesh after OD parting

## Requirement review

| Requirement | Implementation | Evidence status |
|---|---|---|
| Exact axial gap boundaries | `numpy.nextafter` samples immediately before/after exact band edges | Pending CI |
| No numerical bridge | Full outer/inner cross-section zeroed throughout cutoff band | Pending CI |
| Disconnected mesh components | One structured surface mesh per contiguous non-gap interval; merged without point merging | Pending CI |
| Multiple cutoff bands | Overlapping/touching bands are normalized; distinct bands split additional components | Pending CI |
| Sample-budget safety | Exact gap samples are reserved inside `max_z_samples`; too-small budgets fail closed | Pending CI |
| UI transparency | Displays number of remaining connected mesh shells and says this is not B-rep | Pending CI |
| CNC safety gate | Parting remains outside the FANUC turning exporter whitelist | Existing regression gate retained |

## Known limitations

Connected surface mesh components are not independent B-rep solids or a physical kinematic assembly. The simulation does not model chuck jaws, tailstock/subspindle, part support, gravity, cut-off motion, bar feeding or collision. It must not be used to approve machine setup or NC output.

## CI evidence

Pending final main-branch Linux tests, CodeQL, Windows GUI startup probes, portable build, ZIP verification and packaged EXE smoke test.
