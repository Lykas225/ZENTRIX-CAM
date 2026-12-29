# Specification Quality Checklist: Doosan Mill/Turn Machine Configuration Foundation

**Purpose:** Validate requirement quality before implementation; this checklist does not establish implementation status.  
**Created:** 2026-12-29  
**Feature:** ../spec.md

## Content Quality

- [ ] Requirements describe user-visible value and avoid unnecessary implementation detail.
- [ ] In-scope and out-of-scope behavior is explicit.
- [ ] Every requirement can be independently tested.
- [ ] Existing Doosan VMC and generic FANUC behavior is protected by explicit regression requirements.

## Machine and Control Definition

- [ ] Exact Doosan model/variant and FANUC control family/revision are identified or explicitly left unresolved.
- [ ] Linear and rotary axes, directions, travel limits, and rotary centers are covered.
- [ ] Main/sub spindle, synchronization, turret, driven-tool, and milling-spindle configuration are covered.
- [ ] Unknown values cannot be mistaken for default or verified machine data.
- [ ] Readiness states distinguish catalog metadata, configuration completeness, verification, and production approval.

## Data Integrity

- [ ] Schema-v1 to schema-v2 migration behavior is testable and backward compatibility is stated.
- [ ] Save/open round-trip criteria include all existing project sections.
- [ ] Invalid numeric values, duplicate identifiers, and contradictory limits are covered.

## Safety and Acceptance

- [ ] The spec explicitly blocks Mill/Turn NC generation in this milestone.
- [ ] Export-blocking behavior requires no output file and no post-engine invocation.
- [ ] External CPS execution remains consent-based and integrity-checked.
- [ ] Acceptance criteria distinguish software/CI verification from machine-specific validation.
- [ ] The single unresolved machine-identity decision is visible and does not block the configuration-foundation milestone.
