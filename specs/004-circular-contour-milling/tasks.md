# Tasks: 2D Circular Contour Milling

**Spec:** spec.md  
**Plan:** plan.md  
**Branch:** main

## Phase 1 — Specify

- [x] T001 Inspect existing circular pocket, rounded-rectangle contour, milling UI and operation-record architecture.
- [x] T002 Define external/internal offsets, stock boundaries, entry assumptions, chord tolerance and safety boundary.

## Phase 2 — Geometry and persistence

- [x] T003 Implement a bounded external/internal circular contour generator with software cutter-radius offset.
- [x] T004 Add invalid-input, stock-envelope, closure and segment-budget regression tests.
- [x] T005 Add persistent strategy ID and parameter validation for mode, diameter and chord tolerance.

## Phase 3 — UI and workflow

- [x] T006 Add the circular contour strategy, controls, parameter visibility, dispatch and operation snapshot/restore.
- [x] T007 Add an end-to-end GUI, generic linear NC-preview and project save/reopen test.
- [x] T008 Update Russian README and CAM architecture capability documentation.

## Phase 4 — Verification and convergence

- [ ] T009 Run targeted 2D, operation-record, parameter-visibility and end-to-end tests in CI.
- [ ] T010 Run the full pytest suite, CodeQL and Windows portable build/startup/archive checks.
- [ ] T011 Complete requirement-to-evidence convergence review with exact commit, workflow and artifact IDs.

## Definition of Done

- External and internal circles are offset by the physical tool radius and are closed at every depth.
- Segment counts and total moves are bounded; invalid stock geometry fails closed.
- The operation survives save/reopen and remains generic linear preview only.
- Full software and portable Windows CI pass.
