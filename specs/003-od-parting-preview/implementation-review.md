# Implementation review — OD parting preview

## Scope review

| Requirement | Implementation | Evidence status |
|---|---|---|
| Dedicated PARTING insert shape | Implemented in turning tool model | Verified: 739 Linux tests and Windows core tests passed |
| Explicit insert width | PARTING validation and width match validator | Verified by regression tests |
| Radial pass preview | `generate_od_parting_preview` | Verified by geometry regression tests |
| Axial band bounds | Front offset + insert width validated against CAD length | Verified by invalid-boundary regression tests |
| Operation persistence | `turning_parting` strategy and parameters in CAM records | Verified by record normalization and UI capture/restore tests |
| Axisymmetric cutoff simulation | Near-zero profile radius in band; separate piece not created | Verified by simulation regression test; known mesh limitation retained |
| CNC safety gate | Parting omitted from FANUC export whitelist | Code reviewed |
| Documentation | README and architecture updated | Committed with feature |

## Known limitations

No separate detached workpiece body, chip model, insert or holder swept volume, chuck/jaw/tailstock support, machine kinematics, cutoff G-code, or real-machine validation. The generic preset is not a qualified cutting tool.

## CI evidence

- Linux test suite: **739 passed in 7.35 s** — https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52484050543
- Windows CAM core tests and GUI startup probes: passed.
- Windows portable application build: passed.
- Portable ZIP verification: passed (EXE present and size check passed).
- Packaged EXE smoke test: passed; the app remained running through the launch check.
- Windows Portable workflow and artifact: https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52484050559
- CodeQL Python and Actions analyses: passed — https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52484050553

The artifact is `ZENTRIX_CAM_Windows11_Portable` (SHA-256 `8fc42aa5426bd7fa0d18dcb283ed00daa79f9dd3679a8f39ba0405c37792d910`).

Passing CI verifies software packaging and the preview regressions only. It does not validate any specific cutting tool, insert/holder setup, machine kinematics, cutoff support strategy, or real-machine NC program. No parting G-code is emitted.
