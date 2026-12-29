---
name: speckit-analyze
description: Cross-check ZENTRIX CAM specs, plans, tasks, docs, and source for gaps and contradictions.
---

# Spec Kit: Analyze

1. Read the constitution and active spec, plan, and tasks.
2. Compare requirements to plan components and tasks; compare completed tasks to changed source and tests.
3. Identify missing acceptance coverage, conflicting assumptions, schema risks, unsupported machine claims, and untracked scope.
4. Check whether each operation has geometry/toolpath preconditions and each NC output has a profile-specific safety gate.
5. Report findings by severity with concrete path references and recommended corrections.
6. Do not modify code unless implementation/fixes are in scope.
