# Plan: Doosan Turning Profile Reference

1. Confirm the direct post card ID from Autodesk's support reference. Check: public page ID is `doosan_turning`.
2. Add the source ID and the documented A/B/C and turret metadata to the existing lathe profile. Check: profile URL resolves from the ID and the profile remains lathe-only.
3. Preserve unknown card fields. Check: post version, engine minimum and extension remain `None`.
4. Add regression tests for URL, category, operation family and blocked execution. Check: tests cover the no-guess rule.
5. Update Doosan-specific and general post catalog documentation. Check: VMC, standalone Turning and Mill/Turn remain distinct.

No CPS file is copied into the repository and no Autodesk engine execution is added.
