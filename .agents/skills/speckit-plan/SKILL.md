---
name: speckit-plan
description: Produce a repository-informed technical plan for a ZENTRIX CAM feature.
---

# Spec Kit: Plan

1. Read the constitution and active spec. Inspect source, tests, project schema, UI, and CI before proposing file changes.
2. Write plan.md in the active feature directory; separate discovered facts from assumptions and planned design.
3. Identify modules/files, data flow, schema migration, GUI behavior, dependencies, validation, failure handling, backward compatibility, and rollback.
4. For NC/post work, identify exact machine/control inputs, axis/spindle/turret configuration, external engine requirements, golden NC fixtures, and machine-specific validation gates.
5. Include unit, integration, serialization/migration, UI, portable build, and startup checks as appropriate.
6. Prefer the smallest design that preserves current VMC and generic FANUC behavior.
7. Do not claim a machine capability not evidenced by inspected sources. List risks and the evidence required to close each one.
