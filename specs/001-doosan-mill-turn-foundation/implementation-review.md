# Implementation Review: Doosan Mill/Turn Machine Configuration Foundation

**Review date:** 2026-12-29  
**Implementation branch:** `main`  
**Scope:** Persistent machine-configuration foundation only. This review does not approve any machine, controller configuration, postprocessor, or NC program.

## Summary

The data model, configuration dialog, project-schema migration, readiness display, and fail-closed Mill/Turn export guards are implemented. The circular PCD drilling work from the development line is also present in `main`, but is outside the scope of Feature 001.

No physical Doosan machine definition, approved machine reference NC, or validated Mill/Turn post is available in this repository. Therefore the feature deliberately has no user-selectable `Verified` or production-approved state, and Mill/Turn NC export remains disabled.

## Functional requirement evidence

| Requirement | Status | Implementation and evidence |
|---|---|---|
| FR-001 profile remains `doosan_mill_turn_fanuc` and is `mill_turn` only | Implemented | `zentrix_cam/post_profiles.py`; `tests/test_post_profiles.py`; VMC bridge profile-gating tests in `tests/test_autodesk_post_ui.py`. |
| FR-002 exact identity, controller and installed options; unknown remains unknown | Implemented | `MachineConfiguration` in `zentrix_cam/machine_configuration.py`; serialization and dialog tests. |
| FR-003 linear/rotary axes, vectors, limits, rotary centers and installed/enabled state | Implemented | `AxisDefinition` validation and `tests/test_machine_configuration.py`. |
| FR-004 main/sub/milling spindles, RPM/synchronization and turret/driven-tool fields | Implemented | `SpindleDefinition`, `TurretDefinition`; driven-tool readiness checks; tests for missing milling spindle, orientation and synchronization. |
| FR-005 required fields and numeric bounds produce blockers | Implemented | `validate()` and `evaluate_readiness()`; invalid-value, duplicate-ID, unknown-value and boundary tests. |
| FR-006 distinguish catalog-only, incomplete and configured-not-verified | Implemented with deliberate limit | `main.py` status label and readiness model. A Verified/production-approved state is intentionally not exposed. |
| FR-007 persist and restore machine configuration in `.zcam` | Implemented; app adapter tests added | `create_project_snapshot()`, `open_project()`, `cam_project.py`, `tests/test_cam_project_migrations.py`; explicit MainWindow serialization/restore adapters and tests in `tests/test_machine_configuration_persistence.py`. The new adapter tests require CI on this follow-up commit. |
| FR-008 schema-v1 migration with no inferred kinematics | Implemented | `migrate_project_data()`; v1, v2, unknown-version and non-destructive migration tests. |
| FR-009 Mill/Turn export remains blocked | Implemented | `MainWindow.run_autodesk_post()`, `MainWindow.export_fanuc_nc()`; tests assert no Save dialog, output file or Autodesk engine invocation. |
| FR-010 VMC experimental APT and generic FANUC milling/turning remain separate | Regression-covered | `tests/test_autodesk_post_ui.py`, `tests/test_fanuc_post.py`, `tests/test_fanuc_turning_post.py` and full-suite CI. |
| FR-011 catalog, configured machine and approved post are distinct | Implemented/documented | `docs/DOOSAN_POST_PROFILES.md`, `docs/POSTPROCESSOR_ARCHITECTURE.md` and main-window status text. |
| FR-012 malformed axes, duplicate IDs, invalid limits, unsupported controls and non-finite numbers rejected | Implemented | `zentrix_cam/machine_configuration.py`; `tests/test_machine_configuration.py`. |

## Acceptance criteria

| Criterion | Status | Evidence / remaining qualification |
|---|---|---|
| AC-001 select profile and create configuration without enabling NC | Implemented | Profile catalog, configuration dialog and Mill/Turn readiness UI tests. |
| AC-002 list missing/invalid required values | Implemented | Readiness blocker tests and dialog diagnostics tests. |
| AC-003 complete form is still Not Verified | Implemented | `configured_not_verified` tests; `nc_export_allowed` remains false. |
| AC-004 migrate v1 fixture while preserving old information | Implemented | `tests/test_cam_project_migrations.py`. |
| AC-005 save/reopen preserves all machine fields/readiness | Implemented in code; adapter tests added | Project v2 round-trip plus snapshot/restore adapter tests. Full manual desktop save/reopen on Windows has not been reported. |
| AC-006 Mill/Turn export produces no file and never starts Autodesk Post Engine | Implemented | Direct Autodesk and FANUC UI-entry tests in `tests/test_autodesk_post_ui.py`. |
| AC-007 VMC, profile, serialization and FANUC regressions pass | Software CI passed on the final configuration-foundation commit | Linux full test run `52477385002` passed with 672 tests on commit `f221d99`; CodeQL Actions and Python analyses succeeded. |
| AC-008 full pytest and portable Windows workflow pass | Implemented and CI-verified | Windows portable run `52477385100` passed tests, GUI startup probes, PyInstaller, archive verification and packaged EXE smoke-test on `f221d99`. Artifact `18125883513` uploaded successfully. |

## Non-functional requirements

- **NFR-001–NFR-003:** pinned Python/PySide6 environment; model and migration logic are testable without a machine or Autodesk engine; automated model and project tests exist.
- **NFR-004:** the Windows portable workflow remains the delivery path; latest-main portable artifact `18125883513` was verified on `f221d99`.
- **NFR-005:** no secrets or proprietary machine files were added.
- **NFR-006:** latest-main portable startup and archive smoke checks passed on `f221d99`.

## Safety boundary and unresolved inputs

1. Exact Doosan machine model/variant is not known.
2. Exact FANUC 0i/31i series, software revision and installed option list are not confirmed.
3. Actual axes, rotary centers, travel limits, turret configuration, milling spindle orientation and subspindle synchronization are not verified against builder documentation.
4. No approved reference NC program or machine-specific simulator result is available.
5. The Autodesk Doosan Mill/Turn catalog entry remains metadata only in ZENTRIX. A profile name or a complete data-entry form is not post validation.

**Conclusion:** Feature 001's software configuration foundation is implemented and its Linux, CodeQL and Windows portable CI gates passed on `f221d99`. Machine-specific Mill/Turn NC generation must remain disabled until the exact physical machine, control options, reference NC and post are independently validated.
