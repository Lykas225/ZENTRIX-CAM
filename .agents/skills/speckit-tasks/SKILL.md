---
name: speckit-tasks
description: Convert an approved ZENTRIX CAM plan into verifiable implementation tasks.
---

# Spec Kit: Tasks

1. Read the constitution, active spec, and plan.
2. Write tasks.md with stable IDs (T001, T002, ...) and sensible phases.
3. Each task MUST identify outcome, likely files/modules, dependencies, and a verification command or review check.
4. Include tests for success, invalid input, boundaries, serialization and migration, UI gating, and regression.
5. Keep safety gates as explicit tasks; do not let an unchecked profile become executable by omission.
6. Keep tasks independently verifiable. Do not create additional branches for individual tasks.
7. Do not mark tasks complete without evidence.
