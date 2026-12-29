# Feature Specification: Limited FANUC Turning NC Backplot

**Feature ID:** 012  
**Status:** Implemented and verified  
**Created:** 2026-12-29

## Goal

Allow ZENTRIX's existing two-axis generic FANUC turning NC preview to be loaded and visualized in the 3D viewport, without confusing diameter-mode X coordinates with radial geometry or pretending to simulate unsupported cycles.

## Functional requirements

- **FR-001:** Detect the explicit ZENTRIX turning header and dispatch to a dedicated two-axis parser; keep the existing milling parser unchanged.
- **FR-002:** Accept only the emitted metric, absolute XZ plane mode and G54 setup: G21, G18, G90, G98, G40, G80, G97, G50 and G54.
- **FR-003:** Parse only G00/G01 X/Z moves with positive feed on G01 and valid program/tool/end markers.
- **FR-004:** Interpret FANUC turning X as diameter and map to radius X/2 for viewport display; map Y to the spindle centreline and preserve Z relative to G54.
- **FR-005:** Reject diagonal G00 X/Z, negative diameter values, unsupported axes, unknown modes and malformed blocks.
- **FR-006:** Explicitly reject G75/G76 and other canned turning cycles until their expansion is implemented and independently validated.
- **FR-007:** Apply the selected WCS origin before drawing the parsed turning path over CAD geometry.
- **FR-008:** Clearly label the loaded file as a turning backplot and list its limitations.

## Acceptance criteria

1. A generated OD turning G0/G1 program parses with connected moves and X diameter is converted to radial coordinates.
2. A milling NC file still dispatches to the existing parser and preserves existing G81/G83 behavior.
3. G75/G76 are rejected with a clear message; unsupported modes such as G99 do not get silently accepted.
4. Diagonal G00 and invalid diameter moves are rejected.
5. The GUI backplot loads a turning NC file, applies WCS translation and shows a turning-specific label.
6. Existing milling backplot tests continue to pass.
7. Full Linux pytest, CodeQL and Windows portable CI pass.

## Safety boundary

The turning backplot is a text-path visualization only. It does not interpret G75/G76, verify a particular FANUC model, model tool nose radius or offsets, simulate the chuck/jaws/turret, or prove that rapid moves are clear of workholding. It is not a controller simulator or NC safety approval.

## Verification

- Linux run #77: 801 tests passed in 5.41 seconds.
- CodeQL run #254: Python and Actions analyses passed.
- Windows Portable Build #446: all build, archive and application startup checks passed.
- Portable artifact: `18138830132`.
