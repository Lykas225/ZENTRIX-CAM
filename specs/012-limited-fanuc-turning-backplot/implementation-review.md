# Implementation Review — Limited FANUC Turning NC Backplot

**Review date:** 2026-12-29  
**Implementation commit:** `b392b7b3ed4594cc549f50e7eb59a2337349819f`  
**Verified main head:** `c9446bcd5c62cd7a0e47ea7c1589b6bce7773245`  
**Status:** Converged — Linux, CodeQL and Windows Portable CI passed.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 explicit turning dispatch | Passed | `parse_zentrix_fanuc_program` dispatches using the ZENTRIX turning header. |
| FR-002 restricted modal header | Passed | Turning parser requires the emitted G21/G18/G90/G98/G40/G80/G97/G50/G54 modes. |
| FR-003 G00/G01 X/Z only | Passed | Strict two-axis parser validates feed and program/tool/end markers. |
| FR-004 diameter X-to-radius conversion and WCS | Passed | X is divided by two; GUI test compares translated moves to raw G54 parser coordinates plus selected WCS. |
| FR-005 diagonal rapid and invalid block rejection | Passed | Parser rejects simultaneous X/Z G00, negative diameter and unsupported axes/modes. |
| FR-006 canned turning cycles | Extended by Feature 014 | The original backplot rejected both cycles; Feature 014 adds only the limited G75 radial-envelope view while G76 remains blocked. |
| FR-007 WCS translation | Passed | Qt regression test checks exact XYZ translation. |
| FR-008 turning-specific UI label and limitations | Passed | Backplot label and explanatory note distinguish turning from milling. |

## CI and distribution evidence

- Linux: [run #77](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574179) — **801 passed in 5.41s**.
- CodeQL: [run #254](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574177) — Python and Actions analyses succeeded.
- Windows: [Portable Build #446](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52504574207) — all stages succeeded.
- Portable archive: artifact `18138830132`; ZIP verification and packaged EXE startup smoke-test passed.

## Residual limitations

The parser handles the limited generated two-axis G00/G01 subset plus the separate Feature 014 G75 radial-envelope preview. It does not expand P peck increments or R retracts, and continues to reject G76 and other canned cycles. It does not model tool nose compensation, tool offsets, holders, chuck/jaws, turret, tailstock or machine kinematics. It is a visual text backplot, not a machine simulator or NC safety approval.

**Convergence:** Complete.
