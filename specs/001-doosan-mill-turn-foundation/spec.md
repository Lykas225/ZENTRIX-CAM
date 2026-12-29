# Feature Specification: Doosan Mill/Turn Machine Configuration Foundation

**Feature ID:** 001  
**Status:** Configuration foundation implemented; Linux, CodeQL and Windows portable CI passed on 2026-12-29. Exact machine-specific validation target remains unresolved.  
**Created:** 2026-12-29

## Problem and User Value

ZENTRIX CAM contains a Doosan Mill/Turn FANUC profile in its postprocessor catalog, but the profile is metadata-only and cannot be executed. The existing Autodesk APT adapter emits a limited connected XYZ MODE/MILL subset and cannot describe lathe axes, rotary axes, turret selection, driven-tool orientation, spindle/subspindle synchronization, or machine kinematics. The UI correctly blocks the Doosan Mill/Turn profile.

The user needs a path from catalog entry to an accurately configured machine definition without making the profile appear executable before the machine configuration and post are verified.

## Goal

Introduce a persistent, validated Doosan Mill/Turn machine-configuration foundation and clear readiness states. This milestone prepares the application to support a specific Doosan Lynx/Puma-class Mill/Turn configuration later. It does NOT enable Doosan Mill/Turn NC generation.

## User Scenarios

1. A user selects the Doosan Mill/Turn FANUC 0i/31i profile, creates a machine record, and enters the exact machine model and installed control/options. Known values are distinct from unknown or unverified values.
2. A user reviews the configuration and sees missing values such as axis definitions, spindle arrangement, turret/driven-tool capability, travel limits, or control revision. The application explains why the post remains blocked.
3. A user saves a .zcam project, closes it, and reopens it. All entered machine data and readiness state are restored without changing the existing part, stock, operations, tools, fixtures, or post selection.
4. A user opens a schema-v1 .zcam project. The application migrates it explicitly, preserves existing information, and assigns no invented Mill/Turn kinematics.
5. A user tries to generate NC while configuration is incomplete, merely configured, or not independently verified. The application refuses and creates no NC file.

## Functional Requirements

- **FR-001:** Retain profile ID doosan_mill_turn_fanuc and classify it only as mill_turn.
- **FR-002:** Record exact manufacturer, family, model, variant, controller family (FANUC 0i or 31i), control revision, and installed options. Unknown values remain explicitly unknown.
- **FR-003:** Represent linear and rotary axes, axis direction, travel/angle limits, rotary-center information when applicable, and installed/enabled state.
- **FR-004:** Represent main, optional sub-, and milling spindles with identity, orientation and RPM limits; synchronization capability/status; turret count/type/stations; driven-tool capability; and turret indexing-axis references when present.
- **FR-005:** Validate required fields and numeric bounds. Missing or invalid data produces explicit blocking reasons.
- **FR-006:** Distinguish Catalog Only, Incomplete, and Configured — Not Verified. A Verified-for-scope state is deferred until an independent evidence/reviewer workflow exists; this configuration UI MUST NOT self-certify a machine.
- **FR-007:** Store the configuration in the .zcam project and restore it on save/open without loss of existing project data.
- **FR-008:** Include explicit schema migration from version 1. Schema-v1 projects open with information preserved and no inferred machine kinematics.
- **FR-009:** Keep the Doosan Mill/Turn profile blocked from NC generation in this milestone, even for a fully populated configuration form.
- **FR-010:** Keep existing Doosan VMC experimental APT execution and generic FANUC milling/turning preview behavior unchanged.
- **FR-011:** Explain that a catalog profile, configured machine, successful post-engine run, and machine-approved post are different states.
- **FR-012:** Reject malformed axes, duplicated axis IDs, invalid/contradictory limits, unsupported controller values, invalid spindle/turret counts, and non-finite numeric values.
- **FR-013:** If an installed turret is marked as supporting driven tooling, require a separately defined installed milling spindle with known orientation and RPM limits before the configuration can be complete. A supplied turret indexing axis MUST reference a defined rotary machine axis.

## Non-Functional Requirements

- **NFR-001:** Work with pinned Python 3.11 and PySide6.
- **NFR-002:** Configuration and validation are testable without a physical machine or Autodesk Post Engine.
- **NFR-003:** Project save/open and migration paths are deterministic and automated-test covered.
- **NFR-004:** Do not require administrator installation on Windows 11.
- **NFR-005:** Do not add secrets, machine passwords, account tokens, or proprietary machine files to the repository.
- **NFR-006:** The Windows portable build continues to pass startup probes and package smoke test.

## Acceptance Criteria

- **AC-001:** A valid Doosan Mill/Turn profile can be selected and a machine configuration created without enabling NC export.
- **AC-002:** Missing or invalid required machine fields are listed clearly and block the verified state.
- **AC-003:** A complete but unverified configuration displays Configured — Not Verified, not production-ready.
- **AC-004:** A schema-v1 fixture migrates to the new schema and retains all pre-existing project sections apart from documented schema metadata/default additions.
- **AC-005:** Save/reopen preserves all machine configuration fields and readiness state.
- **AC-006:** Attempts to export NC for doosan_mill_turn_fanuc are rejected and create no output file.
- **AC-007:** Existing VMC APT UI tests, post-profile catalog tests, project serialization tests, and FANUC post tests continue to pass.
- **AC-008:** The full pytest suite and GitHub Actions portable Windows workflow pass.
- **AC-009:** A driven-tool turret cannot reach Configured — Not Verified readiness unless an installed milling spindle with known orientation and RPM limits is present; an optional turret indexing-axis reference must resolve to a rotary axis.

## Scope Boundaries

**In scope:** machine-configuration data model and validation; configuration UI; versioned .zcam persistence and schema-v1 migration; readiness/status display; fail-closed NC gating; unit, persistence, GUI, and regression tests.

**Out of scope:** Doosan Mill/Turn NC generation; rotary-axis/C-axis/Y-axis/subspindle/turret/driven-tool strategies; general mill-turn APT/NCI adapter; execution of Doosan Mill/Turn CPS; claiming support for all Lynx/Puma models; machine simulation, collision certification, or production approval.

## Assumptions and Open Decisions

- Current catalog metadata identifies a Doosan Mill/Turn post for FANUC 0i/31i and Lynx/Puma families. This does not identify the user's exact machine.
- The initial machine record is data-driven and has no guessed default axes or spindle/turret arrangements.
- **[NEEDS CLARIFICATION: exact Doosan machine model/variant and installed FANUC control/options for the first machine-specific validation target.]**
- Until that information and approved reference NC are available, this feature is a configuration foundation only.

## Risks

- Schema v2 now migrates v1 projects by adding an empty machine-configuration field; future schema changes must preserve explicit, non-destructive migration behavior.
- The main GUI module is large; configuration UI should be isolated in a dedicated dialog/module where possible.
- Mill/Turn layouts differ substantially; a profile-level default could be mistaken for real machine kinematics.
- A complete configuration form can create false confidence if verification status is not explicit and export remains fail-closed.
