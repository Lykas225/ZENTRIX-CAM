---
name: speckit-implement
description: Implement ZENTRIX CAM tasks incrementally with machine-safety and portability checks.
---

# Spec Kit: Implement

1. Read constitution, active spec, plan, and tasks; inspect branch head and working tree before changing files.
2. Work on the existing project branch unless a branch change is explicitly authorized.
3. Inspect target files and callers before editing. Do not infer hidden APIs or machine settings.
4. Implement tasks in dependency order with focused changes.
5. Add or update tests with each behavior change. Cover failure cases and backward compatibility.
6. Keep geometry, neutral toolpaths, simulation, machine configuration, and postprocessor output separate.
7. Keep machine-specific NC export blocked until all required configuration and validation gates pass.
8. Preserve explicit confirmation, hash checks, safe subprocess invocation, timeouts, and output validation for external CPS.
9. Run relevant pytest tests after each logical change and the complete suite before finishing when possible.
10. Run portable Windows CI for release-critical GUI/package changes. Mark tasks complete only after stated checks pass.
