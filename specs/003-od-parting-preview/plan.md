# Implementation plan — OD parting preview

## Design

1. Extend turning insert taxonomy with PARTING. Keep cutting width shared with GROOVING while enforcing shape-specific validation.
2. Add a dedicated validator that rejects non-PARTING tools and any operation width that differs from the insert's stored width beyond the 0.001 mm UI tolerance.
3. Add a cylindrical-stock radial plunge generator. Use axial band centre = model front Z + user offset + insert width / 2. Calculate radial depth levels, cap at 10,000 passes, and retract outside the stock after each pass.
4. Extend serializable CAM operation types and parameter validation. Preserve the tool ID and measured width in the operation record.
5. Add Qt strategy visibility, automatic PARTING-tool selection, operation capture and restoration.
6. Add an axisymmetric simulation handler. Treat the cut band as a near-zero radius in the profile; do not create an artificial claim that the detached piece is a separate B-rep solid.
7. Keep parting out of the FANUC turning exporter whitelist.
8. Add regression tests and update Russian README/architecture documentation.

## Modules

- `zentrix_cam/turning_tools.py`
- `zentrix_cam/turning_operations.py`
- `zentrix_cam/turning_simulation.py`
- `zentrix_cam/cam_operations.py`
- `zentrix_cam/turning_tool_dialog.py`
- `zentrix_cam/main.py`
- `tests/test_turning_operations.py`
- `tests/test_turning_tools.py`
- `tests/test_turning_simulation.py`
- `tests/test_cam_operations.py`
- `tests/test_turning_ui.py`

## Verification

Run the full Linux test workflow and Windows Portable workflow on the final main commit. CodeQL must also pass. Windows packaging success does not imply machine validation. No real-machine test is in scope.
