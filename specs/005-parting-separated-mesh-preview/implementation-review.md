# Implementation review — separate remaining-stock mesh after OD parting

## Requirement review

| Requirement | Implementation | Evidence status |
|---|---|---|
| Exact axial gap boundaries | `numpy.nextafter` samples immediately before/after exact band edges | Verified by exact-boundary regression test |
| No numerical bridge | Full outer/inner cross-section zeroed throughout cutoff band | Verified by one-gap and multi-gap tests |
| Disconnected mesh components | One welded surface mesh per contiguous non-gap interval; merged without point merging between intervals | Verified: connected-component counts match remaining axial intervals |
| Multiple cutoff bands | Overlapping/touching bands are normalized; distinct bands split additional components | Verified by two-cut, three-component regression test |
| Sample-budget safety | Exact gap samples are reserved inside `max_z_samples`; too-small budgets fail closed | Verified by sample-budget rejection test |
| UI transparency | Displays number of remaining connected mesh shells and says this is not B-rep | Reported in simulation warnings and surfaced in the lathe stock summary |
| CNC safety gate | Parting remains outside the FANUC turning exporter whitelist | Existing regression gate retained |

## Known limitations

Connected surface mesh components are not independent B-rep solids or a physical kinematic assembly. The simulation does not model chuck jaws, tailstock/subspindle, part support, gravity, cut-off motion, bar feeding or collision. It must not be used to approve machine setup or NC output.

## CI evidence

- Linux: **755 passed in 7.20 s** — https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52487296688
- Windows CAM core tests: passed.
- Windows GUI startup probes: passed.
- PyInstaller portable build: passed.
- Portable ZIP verification: passed.
- Packaged EXE smoke test: passed.
- Windows Portable workflow and artifact: https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52487296711
- CodeQL Python and Actions: passed — https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52487296659
- Verified main commit: `490800161e35dd374843e91872e4f469c76dd586`
- Artifact name: `ZENTRIX_CAM_Windows11_Portable`
- Artifact ID: `18129952839`
- Artifact size: `195543341` bytes
- Artifact SHA-256: `d269ddb0ee7b663734ed1911c3bc392c5146e3aa948252a36df39063de84ce5e`

CI verifies code, tests, packaging and startup. It does not validate any particular machine, cutoff insert/holder setup, workholding strategy, kinematics or real-machine NC program.
