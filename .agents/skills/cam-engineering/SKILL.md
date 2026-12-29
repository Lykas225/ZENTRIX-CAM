---
name: cam-engineering
description: Use when working on ZENTRIX CAM geometry, CAD import, machining operations, toolpaths, collision checks, stock simulation, FANUC or Doosan postprocessors, or NC/G-code generation.
---

# ZENTRIX CAM Engineering Workflow

1. Read `AGENTS.md`, `README_RU.md`, and the relevant architecture/postprocessor document before editing.
2. Trace the existing data flow from the UI through operation parameters, toolpath generation, validation, simulation, and postprocessing. Reuse existing domain objects and validation functions.
3. Identify the owning module and tests before changing code. Add a focused regression test first when practical.
4. Keep units explicit and consistent (millimetres, degrees, feed units, spindle units). Validate missing, non-finite, zero, negative, and out-of-range values at module boundaries.
5. For toolpaths, test geometric limits and approach/retract behavior. For collision logic, test fixtures and imported obstacles separately and do not claim continuous collision detection when checks are sampled.
6. For NC output, verify controller dialect, modal state, units, coordinate mode, WCS, tool/offset mapping, spindle/coolant commands, safe retracts, canned-cycle semantics, and unsupported operations. Reject unsupported cases rather than guessing.
7. Preserve existing project-file compatibility and asset-copy behavior. Add migration/default tests when changing the `.zcam` schema.
8. Keep the desktop UI responsive. Move expensive geometry calculations out of blocking UI paths where the existing architecture permits it.
9. Run:
   - `python -m compileall -q zentrix_cam`
   - `QT_QPA_PLATFORM=offscreen PYVISTA_OFF_SCREEN=true python -m pytest -q`
10. Keep all related work on the persistent `main` branch. Do not create task-specific branches or rewrite shared history.

## Safety boundary

Current previews and generic FANUC-style output are not proof that a program is safe for a real machine. Do not remove warnings or present NC output as machine-verified without evidence for the exact machine model, controller options, tooling, fixtures, offsets, and simulator. Preserve explicit user confirmation before any external `.cps` postprocessor is executed.
