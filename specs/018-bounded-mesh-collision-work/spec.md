# Feature Specification: Bounded 3D Mesh Collision Workload

**Feature ID:** 018  
**Status:** Implemented in code; additional budget regression test and CI verification pending  
**Created:** 2026-12-29

## Goal

Prevent expensive imported-mesh collision checks from consuming unbounded time or memory, without silently reducing the requested geometric coverage and reporting a false-clear result.

## Functional requirements

- **FR-001:** Keep sampled pose spacing no coarser than 0.25 mm or half the smaller cutter/holder radius, even when the caller requests a larger spacing.
- **FR-002:** Validate all path coordinates and estimate the complete sample count before constructing translated cutter/holder meshes.
- **FR-003:** Reject a check requiring more than 100,000 sampled poses.
- **FR-004:** Reject a check requiring more than 200,000 worst-case cutter/holder-to-obstacle intersection tests.
- **FR-005:** Never enlarge the sampling step to fit the resource budget.
- **FR-006:** If no mesh obstacles are supplied to the API, return an explicit warning that no geometric intersection check was performed; do not imply that the machine is clear.
- **FR-007:** Keep the existing discrete surface-intersection model and its limitations visible: narrow collisions between samples can be missed; cylindrical tool/holder approximations do not represent full machine geometry.

## Acceptance criteria

1. A tiny tool that would require over 100,000 poses is rejected before translated cutter/holder geometry is created.
2. A path with fewer than 100,000 poses but more than 200,000 intersection pairs is rejected.
3. No-obstacle API calls return an explicit warning that no geometry was checked.
4. Requests within both budgets retain the existing sampling density and collision behavior.
5. The Linux suite, CodeQL and Windows Portable workflow pass on the final commit.

## Safety boundary

This budget is a workload guard, not a more complete collision model. The checker still samples linear moves and can miss collisions narrower than the sample interval. The cutter and holder remain simplified cylinders aligned with machine Z; stock, machine body, spindle, turret, fixtures not supplied as meshes and machine kinematics are not inferred. A clear result is not machine-safety approval.
