# ZENTRIX CAM — Instructions for Coding Agents

## Project facts
- This is a Python 3.11+ **desktop CAM application** built with PySide6, PyVista/VTK and Open CASCADE (OCP). It is not a browser application.
- Application code lives in `zentrix_cam/`; automated tests live in `tests/`.
- Read `README_RU.md` and the relevant documents in `docs/` before changing machining, CAD import, simulation, or postprocessor behavior.
- Do not introduce Playwright or browser-testing dependencies for the desktop UI. Use the existing pytest suite and Qt's offscreen platform for headless test runs.

## Working rules
- Use the persistent `development` branch for ongoing implementation. Do not create a new branch for each task.
- Never commit directly to `main`, force-push, or merge to `main` automatically. Keep changes on `development` and leave final integration for review.
- Inspect existing code and tests before editing. Make the smallest coherent change; avoid broad rewrites and unrelated formatting.
- Do not run multiple agents against the same files at the same time. Assign separate modules or work sequentially.
- Add or update tests for every behavior change. Do not claim a task is complete unless the relevant checks have passed.
- Do not store API keys, passwords, tokens, machine credentials, or customer data in source files, commits, issues, or logs.

## Validation
Run from the repository root:

```bash
python -m compileall -q zentrix_cam
QT_QPA_PLATFORM=offscreen PYVISTA_OFF_SCREEN=true python -m pytest -q
```

On Windows, also use the existing `Build ZENTRIX CAM Portable` workflow for the actual Windows startup probes and portable-package smoke test. Do not replace those Windows checks with Linux-only tests.

## CNC and G-code safety
- Treat all existing NC generation as preliminary/generic unless a specific machine/controller postprocessor has been independently validated.
- Never describe generated G-code as production-ready or safe to run merely because it was generated or passed unit tests.
- Preserve explicit machine, controller, tool, fixture, offset, and postprocessor checks. Do not weaken collision checks or remove warnings to make a test pass.
- Before changing a postprocessor, read its design document and tests; add tests for modal state, units, work offsets, tool changes, retracts, cycles, and boundary conditions as applicable.
- Do not execute user-selected external `.cps` postprocessor scripts automatically. Preserve the existing confirmation and integrity checks.
- Keep simulation limitations explicit. A sampled preview is not a full machine kinematics or swept-volume simulation.

## Completion report
Report changed files, tests actually run and their results, remaining risks, and whether a Windows portable build has been verified. Distinguish tested facts from assumptions.
