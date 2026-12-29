# Tasks: Optional FreeCAD Portable IPT Bridge

- [x] T001 Confirm the external InventorLoader add-on supports IPT parts, not IAM assemblies, and is licensed separately under GPL-2.0.
- [x] T002 Add an isolated FreeCAD macro runner with configuration validation, diagnostics, timeout, process cleanup and STEP size cap.
- [x] T003 Integrate an optional IPT-only route into CAD import while preserving default Inventor COM behavior.
- [x] T004 Store FreeCAD and add-on paths in user-local QSettings, not in .zcam.
- [x] T005 Add explicit setup consent and document third-party add-on limitations.
- [x] T006 Add unit tests for route selection, configuration and macro generation.
- [ ] T007 Run targeted/full pytest, CodeQL and Windows portable build.
- [ ] T008 Test a representative user IPT file in the selected FreeCAD Portable release with the separately installed InventorLoader.
- [ ] T009 Record exact FreeCAD/InventorLoader versions, imported geometry bounds and STEP conversion evidence.

## Definition of Done

- The external route is opt-in and IPT-only.
- No third-party source or FreeCAD binaries are bundled.
- Existing Inventor COM, STEP, IGES and STL paths remain available.
- Automated CI passes.
- Real interoperability is only claimed after a representative IPT is imported successfully on the target FreeCAD release.
