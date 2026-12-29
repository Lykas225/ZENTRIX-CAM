# Tasks: Doosan Mill/Turn Machine Configuration Foundation

**Spec:** spec.md  
**Plan:** plan.md  
**Branch:** main

## Phase 1 — Domain model and validation

- [x] **T001** Inspect current machine/profile/project structures and document compatibility constraints.  
  Paths: zentrix_cam/cam_library.py, zentrix_cam/post_profiles.py, zentrix_cam/cam_project.py.  
  Verify: compare current tests and defaults; record fields without assuming machine geometry.

- [x] **T002** Implement machine identity, axis, spindle, turret, option, and readiness data structures.  
  Path: zentrix_cam/machine_configuration.py.  
  Verify: tests cover valid records, unknown values, duplicate IDs, invalid limits, and non-finite numbers.

- [x] **T003** Implement configuration completeness and fail-closed readiness evaluation.  
  Path: zentrix_cam/machine_configuration.py.  
  Verify: incomplete and unverified records never return an NC-enabled status.

## Phase 2 — Project schema and migration

- [x] **T004** Define the schema-v2 machine configuration representation and schema-v1 migration.  
  Path: zentrix_cam/cam_project.py.  
  Verify: v1 fixtures migrate without invented machine details; invalid future versions are rejected.

- [x] **T005** Add schema-v2 validation and save/open round-trip coverage.  
  Paths: zentrix_cam/cam_project.py, tests/test_cam_project_migrations.py.  
  Verify: project content, custom tools, fixtures, obstacle paths, post profile, and machine configuration survive round-trip.

## Phase 3 — User interface and safety gating

- [x] **T006** Build an isolated machine configuration dialog with identity, controller, axes, spindle, turret, options, and diagnostics sections.  
  Path: zentrix_cam/machine_configuration_dialog.py.  
  Verify: Qt tests load/save values and show all blocking reasons.

- [x] **T007** Integrate the dialog and readiness label with the existing machine/profile selection UI.  
  Path: zentrix_cam/main.py.  
  Verify: profile selection and save/open behavior; existing Doosan VMC button remains enabled only under its current conditions.

- [x] **T008** Enforce the Mill/Turn NC blocker at every NC generation entry point.  
  Paths: relevant post/UI modules identified during implementation.  
  Verify: attempted Doosan Mill/Turn export creates no output file and never launches Autodesk Post Engine.

## Phase 4 — Regression and documentation

- [x] **T009** Add regression tests for existing VMC APT execution, generic FANUC milling, generic FANUC turning, and current Mill/Turn rejection.  
  Paths: tests/test_autodesk_post_ui.py and existing post tests.  
  Verify: targeted test commands in plan pass.

- [x] **T010** Update Doosan profile and CAM architecture documentation with readiness states and schema-v2 configuration.  
  Paths: docs/DOOSAN_POST_PROFILES.md, docs/CAM_ARCHITECTURE.md.  
  Verify: docs match actual code and do not claim a production-ready post.

- [x] **T011** Run the full test suite and portable Windows build workflow.  
  Verify: pytest, startup probes, archive verification, and packaged startup smoke test all pass.  
  Evidence: commit `f221d99`; Linux pytest `672 passed`; CodeQL Actions and Python analyses succeeded; Windows workflow `52477385100` passed CAM tests, GUI startup probes, PyInstaller build, ZIP verification and packaged EXE smoke-test. Artifact `18125883513` (`ZENTRIX_CAM_Windows11_Portable`, 195,490,974 bytes) uploaded successfully.

- [x] **T012** Perform a requirement-to-evidence convergence review.  
  Path: specs/001-doosan-mill-turn-foundation/implementation-review.md.  
  Verify: each FR/AC has code/test evidence or is explicitly blocked/unverified; machine validation is not inferred from CI.

## Definition of Done

- All in-scope requirements have passing software evidence.
- The schema-v1 migration preserves existing projects.
- Doosan Mill/Turn remains blocked from NC generation.
- Existing VMC and generic FANUC paths remain regression-clean.
- No task is marked complete without the verification described above.
