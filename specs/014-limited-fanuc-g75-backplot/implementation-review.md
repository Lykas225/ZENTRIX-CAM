# Implementation Review — Limited FANUC G75 Turning Backplot

**Review date:** 2026-12-29  
**Implementation branch:** main  
**Status:** Implemented; automated verification pending.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 exact two-block pair | Implemented | Strict pending G75 R then G75 X/P/F parser state. |
| FR-002 explicit current X/Z | Implemented | Rejects G75 unless the supported G00/G01 moves established both coordinates. |
| FR-003 R/P/F validation | Implemented | R range, integer P and positive F checks. |
| FR-004 reducing final diameter | Implemented | Requires nonnegative final X smaller than the starting diameter. |
| FR-005 radial fixed-Z envelope and modal update | Implemented | One ToolpathMove at X/2 and unchanged Z; updates current X for later G00. |
| FR-006 visible cycle limitations | Implemented | Toolpath warning and GUI label identify P pecks/R retracts as not simulated. |
| FR-007 G76 and milling separation | Preserved | G76 and other turning cycles still rejected; milling parser untouched. |
| FR-008 G54 and turning label | Preserved | Existing WCS translation path and turning-specific label retained. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 two-position program | Test added | Two distinct fixed-Z envelopes with X diameter conversion. |
| AC-002 P/F/diameter checks | Tests added | Validates positive integral P, positive F and decreasing X. |
| AC-003 malformed/canned cycles | Tests added | Missing/unfinished pair, bad R/P/F/X and G76 rejection. |
| AC-004 UI warning | Test added | GUI loading regression checks the radial-envelope note. |
| AC-005 existing backplot compatibility | Pending CI | Linux test suite. |
| AC-006 full CI | Pending | Linux, CodeQL and Windows Portable. |

## Residual limitations

The parser does not expand the G75 peck cycle or R retract semantics. It displays a radial envelope only. The exact controller series/options and the tool's actual groove width, insert radius and workholding geometry are not simulated. G76 remains unsupported.

**Convergence:** Pending CI.
