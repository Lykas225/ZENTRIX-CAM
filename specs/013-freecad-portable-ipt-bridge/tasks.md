# Tasks: Optional FreeCAD Portable IPT Bridge

- [x] T001 Confirm the external InventorLoader add-on supports IPT parts, not IAM assemblies, and is licensed separately under GPL-2.0.
- [x] T002 Add an isolated FreeCAD macro runner with configuration validation, diagnostics, timeout, process cleanup and STEP size cap.
- [x] T003 Integrate an optional IPT-only route into CAD import while preserving default Inventor COM behavior.
- [x] T004 Store FreeCAD and add-on paths in user-local QSettings, not in .zcam.
- [x] T005 Add explicit setup consent and document third-party add-on limitations.
- [x] T006 Add unit tests for route selection, configuration and macro generation.
- [x] T007 Run targeted/full pytest, CodeQL and Windows portable build: Linux run #80 (805 passed), CodeQL #257 passed, Windows Portable #449 passed.
- [ ] T008 Test a representative user IPT file in the selected FreeCAD Portable release with the separately installed InventorLoader.
- [ ] T009 Record exact FreeCAD/InventorLoader versions, imported geometry bounds and STEP conversion evidence.

## Definition of Done

- The external route is opt-in and IPT-only.
- No third-party source or FreeCAD binaries are bundled.
- Existing Inventor COM, STEP, IGES and STL paths remain available.
- Automated CI passes.
- Real interoperability is only claimed after a representative IPT is imported successfully on the target FreeCAD release.


## Verification Evidence — 2026-12-29

- Implementation commit: `b74d4b50c630ef7193a96d5b77ab500ec2bbd7bd`; compatibility fix: `179a630e2a04c3080bc25ed8f164c389c4e318de`.
- Linux tests run #80 ([52505927239](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52505927239)): **805 passed in 9.53s**.
- CodeQL run #257 ([52505927210](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52505927210)): Python and Actions analyses passed.
- Windows Portable run #449 ([52505927252](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52505927252)): CAM core tests, GUI startup diagnostics, PyInstaller, ZIP verification, packaged EXE smoke-test and artifact upload all passed.
- Artifact ID: `18136979621`, `ZENTRIX_CAM_Windows11_Portable`, 195,569,199 bytes, expires 2027-01-28.
- Downloaded inner product ZIP: 2,182 files, ZIP integrity test passed; SHA-256 `0c82ff56cc6c7c3d84333b10f0a14244733b04c821674bcf313e9e7f3d4e6f68`.

The automated checks exercise the bridge's path validation and mocked STEP-conversion route. They do not execute the external FreeCAD application or prove compatibility with a specific InventorLoader release.
