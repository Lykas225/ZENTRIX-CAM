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

- [ ] **T007** Run targeted 3D roughing tests and the full pytest suite in GitHub Actions.
- [ ] **T008** Confirm the portable Windows build, startup probes, ZIP verification and executable smoke test.
- [ ] **T009** Complete the requirement-to-evidence convergence review and record the commit/workflow IDs.

## Definition of Done

- Invalid oversized cutter footprints fail before padded filter allocation.
- A valid large cutter and all existing previews remain regression-clean.
- All software and Windows portable CI checks pass.
- No NC-export readiness state or postprocessor gating is relaxed.
