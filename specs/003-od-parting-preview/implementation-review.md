# Implementation review — OD parting preview

## Scope review

| Requirement | Implementation | Evidence status |
|---|---|---|
| Dedicated PARTING insert shape | Implemented in turning tool model | Pending CI |
| Explicit insert width | PARTING validation and width match validator | Pending CI |
| Radial pass preview | `generate_od_parting_preview` | Pending CI |
| Axial band bounds | Front offset + insert width validated against CAD length | Pending CI |
| Operation persistence | `turning_parting` strategy and parameters in CAM records | Pending CI |
| Axisymmetric cutoff simulation | Near-zero profile radius in band; separate piece not created | Pending CI |
| CNC safety gate | Parting omitted from FANUC export whitelist | Code reviewed |
| Documentation | README and architecture updated | Committed with feature |

## Known limitations

No separate detached workpiece body, chip model, insert or holder swept volume, chuck/jaw/tailstock support, machine kinematics, cutoff G-code, or real-machine validation. The generic preset is not a qualified cutting tool.

## CI evidence

Pending final main-branch test, CodeQL and Windows Portable runs. Do not mark the feature production-verified.
