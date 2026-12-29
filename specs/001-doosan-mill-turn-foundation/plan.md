# Implementation Plan: Doosan Mill/Turn Machine Configuration Foundation

**Feature:** spec.md  
**Status:** Configuration foundation implemented; external machine verification deferred  
**Target branch:** main (continue existing branch)

## 1. Repository Facts Inspected

- Runtime and packaging are Python 3.11 x64, PySide6 6.8.2, PyVista/PyVistaQt, CadQuery OCP, and PyInstaller; versions are pinned in requirements.txt.
- The app is a desktop Windows 11 portable application. .github/workflows/build-windows.yml runs pytest, staged startup probes, packages the executable, verifies the ZIP, and smoke-tests startup.
- zentrix_cam/post_profiles.py defines doosan_mill_turn_fanuc as a mill_turn catalog profile with FANUC 0i/31i and Lynx/Puma metadata. Catalog profiles default to metadata_only, engine_execution_supported=False, and production_ready=False.
- zentrix_cam/autodesk_post_engine.py writes a limited 3-axis APT MODE/MILL subset; it does not encode Mill/Turn kinematics.
- tests/test_autodesk_post_ui.py explicitly verifies that the Mill/Turn profile is rejected by the current VMC bridge.
- zentrix_cam/cam_project.py uses PROJECT_SCHEMA_VERSION = 2 and migrates schema-v1 projects by adding an empty machine-configuration field without inventing kinematics. It validates machine types mill, lathe, and mill_turn; non-empty operation lists for mill_turn are rejected. Operation histories are limited to mill and lathe.
- zentrix_cam/main.py is large, so new UI should be isolated.

## 2. Proposed Design

### Domain model

Add zentrix_cam/machine_configuration.py with validation-focused data structures for:
- Machine identity: manufacturer, family, exact model, variant, controller family/revision, installed options.
- Axis definitions: stable ID, linear/rotary kind, direction, units, travel/angle limits, optional rotary center, installed/enabled state.
- Spindle definitions: main/sub/milling spindle identity, orientation, RPM limits, synchronization capability and whether present/configured. If both main and subspindles exist, synchronization capability must be explicitly known.
- Turret/tooling systems: turret ID, station count, turret orientation/type, driven-tool capability, optional indexing-axis reference. A driven-tool turret requires a separate installed milling spindle with known orientation and RPM limits; indexing-axis references must resolve to rotary axes.
- Readiness assessment: missing fields, validation errors, configuration completeness, and verification scope.

Use explicit unknown/unset values. Do not seed a guessed Lynx/Puma axis layout.

### Validation and status

- Separate syntactic validity from configuration completeness and independent verification.
- A valid record with missing required facts is Incomplete.
- A complete record without external evidence is Configured — Not Verified.
- This milestone exposes only Catalog Only, Incomplete, and Configured — Not Verified. Verified-for-scope is deferred until an independent evidence/reviewer workflow is specified.
- The Doosan Mill/Turn export path remains disabled in this feature even for a fully populated record.

### Project persistence

- Introduce schema version 2 and a pure migration path from v1 to v2.
- Preserve the existing payload and add only documented schema/configuration fields.
- Version 1 migration MUST NOT invent axes, limits, spindles, turrets, or machine options.
- Keep save atomic and preserve existing asset-copy behavior.
- Add v1 and v2 fixtures for migration and round-trip tests.

### UI

Add zentrix_cam/machine_configuration_dialog.py rather than expanding the main window with a large form. The dialog exposes machine identity, controller, axes, spindle(s), turret(s), options, and readiness diagnostics. Use clear Russian labels and display unknown/unverified data explicitly.

Wire the dialog into the existing machine/profile selection flow with minimal changes to zentrix_cam/main.py. Do not change the VMC bridge's availability conditions.

### Export guard

Keep the existing Mill/Turn export blocker. Preserve explicit type/profile checks at each available NC entry point and the model's `nc_export_allowed = false` readiness invariant. Tests must prove that Mill/Turn does not open a save dialog, create an output file, or launch the Autodesk engine. No APT/CPS process may be launched for Mill/Turn in this milestone.

## 3. Candidate Files

| Path | Planned change |
|---|---|
| zentrix_cam/machine_configuration.py | New domain model, validation, completeness and readiness evaluation |
| zentrix_cam/machine_configuration_dialog.py | New isolated Qt dialog |
| zentrix_cam/cam_project.py | Schema v2, v1 migration, validation and serialization |
| zentrix_cam/main.py | Minimal dialog wiring and profile status/blocked reason |
| tests/test_machine_configuration.py | New model and validation tests |
| tests/test_machine_configuration_dialog.py | New Qt dialog and status tests |
| tests/test_cam_project_migrations.py | New migration and persistence tests |
| tests/test_autodesk_post_ui.py | Regression tests for Mill/Turn blocked and VMC still working |
| docs/DOOSAN_POST_PROFILES.md | Clarify configuration foundation and remaining validation gates |
| docs/CAM_ARCHITECTURE.md | Record machine configuration and schema boundary |

Do not touch the actual Doosan CPS file or redistribute Autodesk binaries.

## 4. Verification Plan

Run in the project environment:

    python -m pytest -q tests/test_machine_configuration.py tests/test_cam_project_migrations.py
    python -m pytest -q tests/test_machine_configuration_dialog.py tests/test_autodesk_post_ui.py
    python -m pytest -q tests/test_post_profiles.py tests/test_autodesk_post_engine.py tests/test_fanuc_post.py tests/test_fanuc_turning_post.py
    python -m pytest -q

Then run Build ZENTRIX CAM Portable on main and verify pytest, Windows startup probes, archive contents, and packaged startup smoke test all pass. A CI build does not verify a real Doosan machine or authorize NC use.

## 5. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Older .zcam projects fail after schema change | Pure v1-to-v2 migration with fixtures and round-trip tests |
| Guessed machine layout enables unsafe output | Unknown values remain explicit; Mill/Turn export always blocked |
| Main-window regression | Isolated dialog and minimal integration; UI tests |
| VMC bridge accidentally changes | Keep its current profile and CPS checks; explicit regression tests |
| Configuration completion is mistaken for post approval | Distinct status copy and no machine-approved state from data entry alone |
| Actual Doosan model differs from generic profile | Keep model-specific NC work out of scope until exact model/options are provided |

## 6. Dependencies and Decisions

- No new Python dependency is planned.
- Exact machine model, control series/revision, and installed options remain unresolved.
- Approved reference NC and a trustworthy machine-specific simulator are required before the later postprocessor-execution milestone.

## 7. Definition of Done

- Requirements FR-001–FR-013 have implementation evidence.
- Schema-v1 migration and schema-v2 round-trip tests pass.
- Existing milling, turning, VMC CPS, and portable startup regressions pass.
- Mill/Turn NC remains blocked at UI and lower-level entry points.
- The full pytest suite and portable Windows workflow pass.
- The final report distinguishes software verification from machine-specific validation.
