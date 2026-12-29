# Implementation Review — Doosan Turning Profile Reference

**Review date:** 2026-12-29  
**Implementation commit:** `96555a71adb545b99a022708ca0311f1971b6e51`  
**Verification head:** `c9446bcd5c62cd7a0e47ea7c1589b6bce7773245`  
**Status:** Implemented; automated CI passed.

## Requirement mapping

| Requirement | Status | Evidence |
|---|---|---|
| Direct Autodesk card ID | Passed | `autodesk_post_id="doosan_turning"`; source URL derived from the card ID. |
| Standalone turning type | Passed | `machine_type="lathe"`, `supported_operations=("turning",)`; `tests/test_post_profiles.py`. |
| FANUC modes and turret mapping | Documented | Modes A/B/C; turret 0 positional, 101/102 QCTP on X-/X+, 103/104 gang tooling on X-/X+. |
| Unknown card fields | Preserved as unknown | Version, minimum engine revision and output extension remain `None`; regression test asserts this. |
| No unsafe execution | Passed | `metadata_only`, `engine_execution_supported=False`, `production_ready=False`. |
| Doosan profile separation | Passed | VMC, standalone Turning and Mill/Turn retain distinct machine categories and supported operation families. |

## CI evidence

- Linux run #77: [52504574179](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574179) — 801 tests passed in 5.41 seconds.
- CodeQL #254: [52504574177](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574177) — Python and Actions analyses passed.
- Windows Portable #446: [52504574207](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574207) — all stages succeeded, including packaged EXE smoke-test.

## Residual limitations

The profile remains Autodesk catalog metadata only. Its exact version, minimum Post Engine revision and output extension were not confirmed and remain unset. There is no validated Doosan-specific conversion from ZENTRIX turning paths to an approved post-engine input. Exact machine/control/turret configuration and approved NC samples are required before any execution path can be considered.

**Convergence:** Automated software verification completed. No execution or production-ready status was added.
