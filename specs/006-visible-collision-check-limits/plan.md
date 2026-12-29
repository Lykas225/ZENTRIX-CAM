# Implementation plan — visible collision-check limitations

## Design

1. Keep all geometry calculations and CollisionReport data unchanged.
2. After constructing a collision report in MainWindow.run_collision_check, build a visible limitations block from report.warnings.
3. Append the block to both result branches:
   - potential collisions found;
   - no issues found in the simplified model.
4. Use neutral styling for the clear state. Preserve the existing red warning state for potential collisions.
5. Preserve the tooltip as a duplicate access path.
6. Add Qt UI tests for clear and issue-found cases using a turning parting record and the built-in generic PARTING preview tool.

## Modules

- zentrix_cam/main.py
- tests/test_turning_ui.py
- README_RU.md
- docs/CAM_ARCHITECTURE.md

## Verification

Run the full Linux test suite, CodeQL, Windows GUI startup probes, Windows portable packaging, ZIP verification and packaged EXE smoke-test. Do not claim the collision checker certifies a machine.
