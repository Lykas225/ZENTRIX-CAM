---
name: speckit-converge
description: Verify ZENTRIX CAM against its feature spec, separating software tests from machine prove-out.
---

# Spec Kit: Converge

1. Read constitution, active spec, plan, tasks, and final diff.
2. Build a requirement-to-evidence matrix for every functional requirement and success criterion.
3. Review geometry, coordinates, units, serialization, migrations, UI gating, postprocessor invocation, and failure handling as applicable.
4. Run relevant pytest and build checks; state exact commands and results.
5. Distinguish static review, unit tests, GUI tests, portable startup tests, simulator review, and physical machine prove-out.
6. For NC work, require model/control-specific golden output and independent machine simulation before claiming machine validation.
7. Fix in-scope gaps where safe and rerun checks. Otherwise mark blocked, partial, or unverified.
8. Return Converged, Partially Converged, or Not Converged, with residual risks.
