# Implementation Review: CAD Unit Normalization

**Review date:** 2026-12-29  
**Implementation commit:** `df47ea7865e52d5ac72cf0c1f69223e7ea39f5b5`  
**Verification commit:** `033f2347c3ae5a25b79fbbd184e44adb847f19ac`  
**Status:** Automated verification passed.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 STEP/STP inch and mm units normalize to mm without a second scale | Verified | `cad_scale_to_mm`; real inch-source STEP reader test; Linux run #67. |
| FR-002 Inventor IPT/IAM avoids a second scale after temporary STEP conversion | Implemented and regression-covered | Inventor conversion tests plus shared STEP unit policy; real Inventor installation remains an external prerequisite. |
| FR-003 STL keeps manual mm/inch scaling | Verified | Unit-policy test asserts 1.0 and 25.4 scales; Linux run #67. |
| FR-004 Imported 3D obstacles use the same policy | Verified | Main-window obstacle import uses `cad_scale_to_mm`; targeted tests and full suite. |
| FR-005 Legacy obstacle scale 25.4 is ignored for unit-aware CAD formats | Verified in code | Project restore normalizes STEP/IGES/Inventor obstacle scale; full Linux and Windows test suites passed. |
| FR-006 UI clearly identifies STL-only manual scale selection | Verified in code | Updated unit selector label and tooltip. |
| FR-007 Real inch-source STEP and IGES imports retain physical dimensions in mm | Verified | Generated inch-source STEP/IGES reader tests; full Linux run #67 passed. |

## CI evidence

- Linux tests run #67: [52494407959](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52494407959) — **793 passed in 8.08 seconds**.
- CodeQL run #244: [52494407965](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52494407965) — success for Python and Actions analyses.
- Windows Portable run #436: [52494407956](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52494407956) — CAM tests, GUI startup diagnostics, PyInstaller, ZIP verification, packaged EXE smoke-test and artifact upload all passed.
- Windows artifact ID: `18134046162`, 195,554,601 bytes.
- Downloaded product ZIP independently passed CRC/ZIP validation and contained `ZENTRIX_CAM.exe` and the Inventor COM bridge modules.

## Remaining qualification

The automated Inventor conversion tests mock the Windows COM boundary. A real `.ipt` import still requires Autodesk Inventor installed, activated and registered with COM on the target Windows PC. This review does not certify CAD geometry, model orientation, stock setup, toolpaths, collision results or NC output.

**Conclusion:** Feature 008 is converged for the documented software scope. Its automated validation is complete; physical Inventor interoperability remains to be confirmed on a target PC.
