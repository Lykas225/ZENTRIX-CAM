# Implementation Review — FreeCAD Portable IPT Bridge

**Status:** Experimental implementation; automated CI passed, real FreeCAD/InventorLoader interoperability still pending.

## Evidence mapping

| Requirement | Implementation | Evidence |
|---|---|---|
| External add-on not bundled | Passed | Path-based integration only; no InventorLoader source copied to this repository. |
| IPT-only FreeCAD route | Passed by unit test | `load_cad` selects FreeCAD only for `.ipt` with both settings; existing `.iam` route remains COM. |
| Bounded process | Implemented | subprocess argument list, timeout, output cap and cleanup; actual FreeCAD process still needs manual validation. |
| User-local settings | QSettings | No settings fields added to .zcam. |
| Existing CAD behavior | Defaults unchanged with no bridge configuration | Legacy CAD tests. |

## Outstanding validation

- Install official FreeCAD Portable on a Windows PC.
- Install a compatible version of InventorLoader separately.
- Import at least one IPT part saved from a known Inventor version.
- Compare STEP output dimensions/bounds against the source.
- Record FreeCAD version, add-on commit/release, Inventor file version and any missing geometry.
- Confirm the FreeCAD process exits or is reliably terminated after export.

No IAM support is claimed for this bridge. No production CAM/NC capability is implied.

## Automated CI evidence — 2026-12-29

- Linux run #80: [52505927239](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52505927239) — 805 passed in 9.53s.
- CodeQL run #257: [52505927210](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52505927210) — Python and Actions analyses passed.
- Windows Portable run #449: [52505927252](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52505927252) — full portable build, ZIP verification and packaged EXE startup smoke-test passed.
- Artifact ID: `18136979621`; 2,182 files in the inner ZIP; SHA-256 `0c82ff56cc6c7c3d84333b10f0a14244733b04c821674bcf313e9e7f3d4e6f68`.

**Convergence:** Automated CI complete. Manual FreeCAD Portable + representative IPT import remains pending.
