# Tasks: 3D Roughing Cutter-Footprint Guard

**Spec:** `spec.md`  
**Plan:** `plan.md`  
**Branch:** `main`

## Phase 1 — Specify and inspect

- [x] **T001** Inspect the 3D roughing filter, tool validation and existing tests.
- [x] **T002** Record the failure mode, fit criterion, scope and NC safety boundary in the feature specification.

## Phase 2 — Implement

- [x] **T003** Add a stock-relative conservative footprint check before filter-radius calculation and allocation.
- [x] **T004** Add a defensive bound for integer filter radii against the sampled grid dimensions.
- [x] **T005** Add regression coverage proving oversized cutters are rejected before filter allocation.
- [x] **T006** Add coverage proving a large cutter that fits the conservative stock envelope still generates a path.

## Phase 3 — Verify and converge

- [x] **T007** Run targeted 3D roughing tests and the full pytest suite in GitHub Actions. Linux full suite passed in run 52481883710 on merge commit feadd6c.
- [x] **T008** Confirm the portable Windows build, startup probes, ZIP verification and executable smoke test. Workflow 52481883621 passed all stages on feadd6c.
- [x] **T009** Complete the requirement-to-evidence convergence review and record the commit/workflow IDs. Review: implementation-review.md; Linux tests 52481883710, CodeQL 52481883632, Windows portable 52481883621.

## Definition of Done

- Invalid oversized cutter footprints fail before padded filter allocation.
- A valid large cutter and all existing previews remain regression-clean.
- All software and Windows portable CI checks pass.
- No NC-export readiness state or postprocessor gating is relaxed.
