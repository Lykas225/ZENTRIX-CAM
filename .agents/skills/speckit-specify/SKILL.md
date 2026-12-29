---
name: speckit-specify
description: Create a testable ZENTRIX CAM feature specification before technical planning or implementation.
---

# Spec Kit: Specify

1. Read the constitution, README_RU.md, relevant architecture/postprocessor docs, and existing specs.
2. Create one feature directory under specs/NNN-feature-name/.
3. Describe user problem, goals, journeys, functional and non-functional requirements, key data, assumptions, out-of-scope work, risks, and measurable success criteria.
4. Phrase requirements in user-observable and individually testable terms. Distinguish current behavior from desired behavior and cite repository paths.
5. For CAD/CAM requirements, cover units, coordinates, tools/holders, stock, fixtures, toolpath validity, simulation, collisions, postprocessor constraints, and output verification as applicable.
6. Never infer machine kinematics, axis directions, spindle/turret behavior, controller options, limits, or M-codes from a vendor/model family.
7. Use at most three clarification markers, only for decisions that materially affect the design and have no safe default.
8. Add an unchecked requirements-quality checklist. Do not write application source in this stage.
