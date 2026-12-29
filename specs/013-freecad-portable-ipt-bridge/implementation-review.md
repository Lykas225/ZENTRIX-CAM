# Implementation Review — FreeCAD Portable IPT Bridge

**Status:** Experimental implementation; automated and real-application verification pending.

## Evidence mapping

| Requirement | Implementation | Evidence |
|---|---|---|
| External add-on not bundled | Path-based integration only | No InventorLoader source copied to this repository. |
| IPT-only FreeCAD route | `load_cad` selects FreeCAD only for `.ipt` with both settings | Existing `.iam` route remains COM. |
| Bounded process | subprocess argument list, timeout, output cap and cleanup | Mock-based tests. |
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

**Convergence:** Pending CI and a real IPT interoperability test.
