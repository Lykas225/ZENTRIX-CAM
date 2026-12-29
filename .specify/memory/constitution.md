# ZENTRIX CAM Project Constitution

**Version:** 1.0.0  
**Ratified:** 2026-12-29  
**Last Amended:** 2026-12-29

## Mission

ZENTRIX CAM is a portable Windows CAM application for preparing milling, turning, and ultimately mill-turn machining workflows. It is an active engineering project, not a production-certified CAM system.

## Principles

### 1. Machine Safety and Honest Readiness States

- MUST distinguish catalog metadata, configured machine data, reviewed configuration, simulation-verified output, and machine-approved output.
- MUST block NC export whenever required machine, controller, axis, tool, workholding, or post properties are missing or unverified.
- MUST NOT infer kinematics, axis directions, limits, M-codes, turret behavior, spindle synchronization, or control options from a machine-family name.
- MUST provide actionable validation errors rather than silently selecting defaults for safety-critical fields.
- A successful postprocessor exit code MUST NOT be treated as proof of machine compatibility or production readiness.

### 2. Geometry and Toolpath Correctness

- MUST keep imported CAD geometry, stock, fixtures, tools, neutral toolpaths, simulation state, and postprocessor output as distinct concepts.
- MUST record units and coordinate transformations explicitly; internal calculations use millimetres.
- MUST validate finite coordinates, continuity, limits, clearances, tool geometry, and strategy-specific preconditions before simulation or export.
- MUST describe simplified simulations and collision checks honestly; a raster, sampled mesh, or axisymmetric preview is not a full solid or continuous swept-volume simulation.

### 3. Machine-Specific Postprocessors

- A postprocessor profile MUST identify its machine category and controller family.
- MUST keep Doosan VMC, Doosan Turning, and Doosan Mill/Turn configurations separate.
- MUST treat Autodesk CPS files as external executable code and preserve explicit user consent, integrity checks, safe process invocation, and output validation.
- MUST NOT redistribute Autodesk executables or post files without verified permission and license review.
- Generic FANUC output MUST NOT be presented as compatible with every FANUC-controlled machine.
- Production readiness requires approved reference output and machine-specific simulation/prove-out evidence.

### 4. Portable Windows Delivery

- The primary delivery target is a portable Windows 11 application that does not require the user to install Python or run an administrator installer.
- MUST preserve declared Python, PySide6, geometry-kernel, and packaging constraints unless a planned upgrade is reviewed.
- MUST keep the portable build reproducible through the repository's GitHub Actions workflow.
- MUST test startup boundaries and the packaged executable, not just Python imports.
- MUST state when a feature depends on software installed on the user's PC, such as Autodesk Inventor or Autodesk Post Engine.

### 5. CAD Import and Project Integrity

- MUST report which import formats are native, converted, experimental, or unsupported.
- MUST NOT describe IPT support as native when conversion relies on Autodesk Inventor automation on the same PC.
- MUST preserve source units, orientation, file references, and conversion diagnostics.
- The versioned .zcam project format MUST have explicit backward migration whenever its schema changes.
- Save operations MUST be atomic and MUST NOT leave partially updated project files or asset folders on failure.

### 6. Maintainable, Testable Changes

- Every multi-step feature MUST have a specification, implementation plan, task list, and evidence-based convergence review.
- Changes MUST remain focused and reuse established project patterns where possible.
- Add or update tests alongside behavior changes. Cover valid cases, invalid input, boundaries, migration, and regression paths.
- Do not silently relax validation to make a test or UI action pass.
- A task is complete only after its stated verification has passed.
- CI, static inspection, unit tests, packaged startup tests, simulation, and physical machine prove-out MUST be reported as different evidence levels.

### 7. Single Working Branch and Traceable History

- MUST continue on the existing project working branch unless the user explicitly authorizes a branch change.
- MUST NOT create a new branch for every feature or small commit.
- MUST inspect the current branch head before writing and use a non-forced, expected-head update when committing through GitHub.
- Group related documentation or implementation work into coherent commits.
- MUST NOT force-push or rewrite repository history without explicit authorization.

## Development Workflow

For each material feature, apply the Spec Kit sequence: Constitution, Specify, Clarify, Plan, Tasks, Implement, and Converge. Small documentation-only changes may use a proportionate workflow, but still require a diff review.

## Governance

This constitution is the project-level source of development rules. Amendments MUST be recorded here and follow semantic versioning: MAJOR for incompatible governance changes, MINOR for new principles, PATCH for clarification. Every plan and final report MUST list deviations. Unknown machine-specific information MUST remain explicit and MUST NOT be replaced with invented defaults.
