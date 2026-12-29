# Feature 007 — Portable user tool library

## Status

Implementation in progress. This feature adds a portable exchange format for user-created milling and turning tools. It does not modify machining strategies or NC output.

## User story

As a CAM programmer, I want to export my custom cutters, turning inserts and holders from one project and import them into another without rebuilding each tool definition manually.

## Functional requirements

- **FR-001:** Export custom milling tools and custom turning tools into one .ztlib file.
- **FR-002:** Do not export built-in application tools; their definitions remain owned by the application.
- **FR-003:** Use UTF-8 JSON with format identifier zentrix-cam-tool-library and schema version 1.
- **FR-004:** Validate each milling record using the existing milling tool record validator and each turning record using the existing turning tool validator.
- **FR-005:** Reject unknown top-level sections, unsupported schema versions, unknown nested fields, malformed records, non-finite numeric values, more than 500 tools, and files over 5 MiB.
- **FR-006:** Reject IDs that conflict with built-in or existing tools in the corresponding tool family.
- **FR-007:** Reject case-insensitive name conflicts with built-in, existing or other incoming tools within the same tool family.
- **FR-008:** Import both tool families atomically: if either family fails validation, neither family is added.
- **FR-009:** Import is additive only. It must not delete, overwrite, rename or remap existing tools or operation references.
- **FR-010:** Write exported files through a temporary file and atomic replacement so a failed export does not truncate an existing library file.
- **FR-011:** Provide File-menu actions for export and import.
- **FR-012:** After import, refresh both tool selectors and the project tree; imported records become persistent when the user saves the current .zcam project.

## Safety and compatibility

- Milling and turning tools remain separate namespaces and are not interchangeable.
- Existing operation records are never rewritten during import.
- A tool library file does not include CAD geometry, postprocessors, machine kinematics, cutting recipes or NC programs.
- The generic PARTING preset and other built-in presets are not qualified manufacturer tool data.
- The library file is data only and contains no executable content.

## Acceptance criteria

1. A round-trip test preserves all supported fields for one milling and one turning tool.
2. Built-in tool IDs and built-in names cannot be injected into either custom library.
3. Duplicate IDs and case-insensitive duplicate names are rejected.
4. Import conflict checks include both built-in and existing project tool records.
5. Validation failure in either tool family results in zero imported records in either family.
6. Importing valid records adds them to the project and refreshes both selectors without changing existing operations.
7. Export is deterministic, UTF-8 and atomic; malformed, oversized and non-finite files are rejected.
8. Linux tests, CodeQL, Windows GUI startup probes and Windows Portable ZIP/EXE checks pass.
