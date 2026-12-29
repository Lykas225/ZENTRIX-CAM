# Implementation Review — helical entry for circular contours

**Review date:** 2026-12-29  
**Implementation branch:** main  
**Status:** Implemented; automated CI passed on 2026-12-29. Machine prove-out is not claimed.

## Requirement-to-evidence review

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 vertical/helix modes and default | Implemented | generate_circular_contour_toolpath; default remains vertical. |
| FR-002 first helical turn from stock top | Implemented | Continuous linearized turn with interpolated Z. |
| FR-003 continuous levels, full-depth lap and final retract | Implemented | Helical path remains connected across depth levels; no intermediate retract or fixed-XY plunge. |
| FR-004 vertical center-cut requirement | Preserved | Existing vertical mode still uses the shared center-cutting gate. |
| FR-005 helix without axial cutting requirement and 3° cap | Implemented | Helical mode bypasses fixed-XY plunge gate and has a chordal slope preflight. |
| FR-006 actual polyline length and move budget | Implemented | Preflight uses segment chord length and budget includes ramp plus full-depth laps. |
| FR-007 UI and project persistence | Implemented | Entry combo, capture/restore, dispatch and legacy default to vertical. |
| FR-008 stock and path checks | Preserved | Existing envelope, chord, continuity and generic NC paths retained. |
| FR-009 NC readiness blockers | Preserved by scope | No postprocessor or readiness code changed. |

## Acceptance review

| Criterion | Status | Evidence |
|---|---|---|
| AC-001 legacy vertical behavior | Verified | Existing center-cutting rejection and default path regression; Linux run #67 passed. |
| AC-002 one-turn ramp and finish lap | Verified | Helix geometry regression; Linux run #67 passed. |
| AC-003 chordal slope bound | Verified | Maximum segment angle assertion and over-steep rejection; Linux run #67 passed. |
| AC-004 non-center-cutting helix | Verified | Helix operation test uses a non-center-cutting end mill and rejects fixed-XY plunges below stock top; Linux run #67 passed. |
| AC-005 continuous depth sequence | Verified | Helical sequence continuity and no intermediate fixed-XY descent; Linux run #67 passed. |
| AC-006 UI and .zcam persistence | Verified | Visibility, legacy restore and GUI project round-trip; Linux run #67 and Windows CAM core tests passed. |
| AC-007 full CI | Verified | Linux run #67: 793 passed; CodeQL #244: success; Windows Portable #436: success including ZIP verification and packaged EXE smoke-test. |
| AC-008 no production post claims | Preserved by scope | No arcs, compensation or readiness state added. |

## Residual limitations

The 3° cap is a geometric software limit, not a cutter-manufacturer capability database. Tool ramping limits, material, fixture and spindle conditions remain external verification requirements. The helical path is a linearized preview and is not a continuous swept-volume simulation or machine-certified NC program.

**Convergence:** Automated CI verified on 2026-12-29 (Linux tests #67, CodeQL #244, Windows Portable #436).


## Exact Automated Evidence — 2026-12-29

- Source commit: `033f2347c3ae5a25b79fbbd184e44adb847f19ac`.
- Linux test workflow: run #67, ID `52494407959`, result `793 passed in 8.08s`.
- Security analysis: CodeQL run #244, ID `52494407965`, conclusion `success`.
- Windows portable workflow: run #436, ID `52494407956`, conclusion `success`.
- Windows job stages completed: core tests, GUI startup diagnostics, PyInstaller portable build, packaging, ZIP verification, packaged EXE 15-second startup smoke-test and artifact upload.
- Artifact name: `ZENTRIX_CAM_Windows11_Portable`; ID `18134046162`; size 195,554,601 bytes; expiry 2027-01-28.
- The downloaded inner product ZIP was independently checked with `unzip -t` and contains 2,182 files, including `ZENTRIX_CAM.exe` (15,286,132 bytes).

## Convergence

All automated acceptance criteria in this feature passed. Remaining exclusions are unchanged: no machine-specific post approval, no verified cutter ramp envelope, no continuous swept-volume simulation and no physical CNC prove-out. The 3° criterion is only a software geometry guard.
