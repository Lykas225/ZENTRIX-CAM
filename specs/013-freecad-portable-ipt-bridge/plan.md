# Plan: Optional FreeCAD Portable IPT Bridge

1. Add an isolated helper module to validate the user-selected FreeCAD GUI executable and external InventorLoader directory.
2. Generate a temporary FreeCAD macro that sets InventorLoader's documented STEP strategy, imports one IPT part and exports geometry to a temporary STEP file.
3. Launch FreeCAD with an argument array and `shell=False`; use a request/result file, log tail, timeout, process cleanup and a STEP output-size cap.
4. Add optional parameters to `cad_import.load_cad`. Use the FreeCAD route only for IPT when both local paths are configured; keep IAM on Inventor COM and leave unconfigured IPT behavior unchanged.
5. Add File-menu configuration using QSettings. Keep paths outside .zcam and display the external add-on/license/compatibility limitations.
6. Route ordinary model imports, 3D obstacles and saved-project re-import through the same local FreeCAD configuration.
7. Add mock-based tests for configuration, route selection and generated macro; run full Linux tests, CodeQL and Windows portable workflow.
8. Record a manual FreeCAD Portable + sample IPT interoperability check before considering the route generally supported.

## Limitations

The external add-on must be installed separately, has GPL-2.0 terms and is not redistributed. The bridge is experimental until tested against the exact FreeCAD release and representative IPT files. IAM is not supported by this route.
