# Implementation Review — Doosan Turning Profile Reference

**Status:** Implemented; automated verification pending.

## Requirement mapping

| Requirement | Implementation | Evidence |
|---|---|---|
| Direct Autodesk card ID | `autodesk_post_id="doosan_turning"` | Profile source URL is derived from the ID. |
| Standalone turning type | `machine_type="lathe"`, `supported_operations=("turning",)` | Existing category separation plus new assertions. |
| FANUC modes and turret mapping | Added to compatibility note and docs | Autodesk's reference and support link. |
| Unknown card fields | Version, engine minimum and extension stay unset | Unit test explicitly checks all three are `None`. |
| No unsafe execution | metadata-only, execution false, production-ready false | Assertions and existing catalogue-wide status test. |

## Residual limitations

The direct post's complete current card metadata has not yet been confirmed, and there is no validated Doosan-specific adapter from ZENTRIX's turning paths into Autodesk's accepted intermediate input. Exact machine/control/turret configuration and approved NC samples are also required before any execution path can be considered.

**Convergence:** Pending CI.
