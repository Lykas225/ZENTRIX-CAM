# Tasks — bounded 3D mesh collision workload

- [x] T001 Define explicit pose and intersection-pair workload budgets.
- [x] T002 Estimate workload before constructing translated cutter/holder meshes.
- [x] T003 Reject over-budget work without increasing sample spacing.
- [x] T004 Return an explicit no-geometry-checked warning for API calls with no mesh obstacles.
- [x] T005 Add regression coverage for excessive pose count and no-obstacle calls.
- [x] T006 Document the resource limits and the discrete collision-model boundary.
- [x] T007 Add regression coverage that exceeds the intersection-pair budget while remaining below the pose budget.
- [ ] T008 Run targeted tests, full Linux pytest, CodeQL and Windows Portable CI on the final commit.
- [ ] T009 Complete the implementation review; do not infer machine-safety approval.

## Definition of Done

- The checker rejects both excessive pose counts and excessive intersection-pair counts.
- It does not silently reduce the sample density to fit the budget.
- It reports no-obstacle checks as not geometrically executed.
- All software CI checks pass on the final commit.
