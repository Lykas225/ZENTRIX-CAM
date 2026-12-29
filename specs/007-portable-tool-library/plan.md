# Implementation plan — portable tool library

## Design

1. Add a dedicated module for the .ztlib exchange document, separate from .zcam project persistence.
2. Reuse existing milling and turning record validators and serializers.
3. Validate file envelope, exact known record fields, schema version, file size and total tool count.
4. Validate ID conflicts and case-insensitive name conflicts against built-in and current project libraries before returning additions.
5. Make the parser return two staged dictionaries without mutating application state.
6. Implement atomic file export using a temporary file in the destination folder and os.replace.
7. Add File-menu actions. The import action adds both staged dictionaries only after all checks succeed, then refreshes selectors and the project tree.
8. Add unit and UI integration tests, update the README and architecture documentation, and record Spec Kit evidence.

## Modules

- zentrix_cam/tool_library_io.py
- zentrix_cam/main.py
- tests/test_tool_library_io.py
- tests/test_turning_ui.py
- README_RU.md
- docs/CAM_ARCHITECTURE.md

## Verification

Run the full Linux test suite, CodeQL, Windows CAM core tests, GUI startup probes, portable packaging, ZIP verification and packaged EXE smoke-test on the final main commit. No CNC machine or postprocessor behavior is changed.
