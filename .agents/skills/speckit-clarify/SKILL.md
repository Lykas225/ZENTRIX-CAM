---
name: speckit-clarify
description: Resolve material ambiguities in a ZENTRIX CAM specification before implementation planning.
---

# Spec Kit: Clarify

1. Read the active spec, constitution, architecture docs, and relevant code.
2. Inspect scope, geometry, units, coordinates, machine identity, axes, spindles, turrets, tooling, workholding, controller options, dependencies, failure handling, and acceptance criteria as relevant.
3. Separate material unknowns from implementation choices the plan can safely decide.
4. Ask at most five questions total, one at a time; do not repeat already known information.
5. Recommend an answer when evidence supports one. Never invent safety-critical machine details.
6. Record answers in the spec and remove resolved markers.
7. Re-check the specification for contradictions and testability. Do not implement code here.
