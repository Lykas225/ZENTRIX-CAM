# Implementation Review — Limited FANUC G75 Turning Backplot

**Review date:** 2026-12-29  
**Implementation commit:** `3db0ecfb6173eb11fd7759bb052be6053da5b0d9`  
**Strict G75 allow-list correction:** `77493b0f22c95f431aeb4d6ad7d9e3427eea5591`  
**Verified main head:** `77493b0f22c95f431aeb4d6ad7d9e3427eea5591`  
**Status:** Converged — Linux, CodeQL and Windows Portable CI passed.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 exact two-block pair | Passed | Strict pending G75 R then G75 X/P/F parser state; other forms rejected. |
| FR-002 explicit current X/Z | Passed | Rejects G75 unless the supported G00/G01 moves established both coordinates. |
| FR-003 R/P/F validation | Passed | R range, integer P and positive F checks. |
| FR-004 reducing final diameter | Passed | Requires nonnegative final X smaller than the starting diameter. |
| FR-005 radial fixed-Z envelope and modal update | Passed | One ToolpathMove at X/2 and unchanged Z; updates current X for later G00. |
| FR-006 visible cycle limitations | Passed | Toolpath warning and GUI label identify P pecks/R retracts as not simulated. |
| FR-007 G76 and milling separation | Preserved | G76 and other turning cycles still rejected; milling parser untouched. |
| FR-008 G54 and turning label | Passed | Existing WCS translation path and turning-specific label retained. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 two-position program | Passed | Two distinct fixed-Z envelopes with X diameter conversion. |
| AC-002 P/F/diameter checks | Passed | Positive integral P, positive F and decreasing X tests. |
| AC-003 malformed/canned cycles | Passed | Missing/unfinished pair, invalid R/P/F/X and G76 rejection. |
| AC-004 UI warning | Passed | GUI regression verifies radial-envelope and P/R limitation text. |
| AC-005 existing backplot compatibility | Passed | Full Linux regression suite passed. |
| AC-006 full CI | Passed | Linux run #84, CodeQL #261 and Windows Portable Build #453. |

## CI and distribution evidence

- Linux: [run #84](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52508747866) — **815 tests passed**.
- CodeQL: [run #261](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52508747853) — Python and Actions analyses succeeded.
- Windows: [Portable Build #453](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52508747805) — all stages succeeded.
- Portable artifact: `18139009110`; ZIP verification and packaged EXE startup smoke-test passed.
- ZIP SHA-256: `2820b47fe4e8852a4f12ab0143eb103ebd8abf088f624225defbce5476c282f1`.

## Residual limitations

The parser does not expand the G75 peck cycle or R retract semantics. It displays a radial envelope only. The exact controller series/options and the tool's actual groove width, insert radius and workholding geometry are not simulated. G76 remains unsupported.

**Convergence:** Complete.
