# CAD import formats and prerequisites

## Supported input paths

| Format | Import path | Local requirement |
|---|---|---|
| STEP / STP | Open CASCADE reader, then mesh validation | No Autodesk software |
| IGES / IGS | Open CASCADE reader, then mesh validation | No Autodesk software |
| STL | PyVista surface reader, then triangle/coordinate validation | No Autodesk software |
| Inventor IPT | Autodesk Inventor COM automation exports a temporary STEP copy; Open CASCADE reads and validates the part mesh | Autodesk Inventor must be installed, activated and COM-registered on the same Windows PC |
| Inventor IAM | Autodesk Inventor COM automation exports a temporary STEP copy; Open CASCADE reads and validates one flattened assembly mesh | Autodesk Inventor must be installed, activated and COM-registered on the same Windows PC |

Native Inventor component-tree import, assembly constraints/mates, drawings and per-component CAM setups are not implemented. IAM is supported only as one flattened triangulated mesh. ZENTRIX detects the `.iam` source extension, labels the model as preview-only, and disables stock calculation, toolpath calculation and all NC/post-engine entry points for that top-level assembly. Import the individual `.ipt` component that is to be machined.

## Inventor import lifecycle (IPT / IAM)

1. ZENTRIX checks that the selected Inventor file path exists and that the application is running on Windows.
2. It initializes COM and attaches to an existing Inventor session, or starts Inventor if none is running.
3. It searches the Inventor document collection for the selected source document. If the source document is already open, ZENTRIX reuses that in-memory document and leaves its lifecycle to the user. If it cannot safely inspect the collection or an item's path, the import aborts rather than guessing that the part is closed.
4. Otherwise, ZENTRIX opens the selected source document invisibly and records that this importer owns the opened document.
5. The Inventor STEP translator writes a temporary STEP copy. ZENTRIX reads it with Open CASCADE and creates a validated triangular surface mesh.
6. The temporary STEP directory is deleted. Only a document opened by this import operation is closed; an already-open user document is never closed by the importer.

The IPT or IAM source file is not saved or modified by this import operation. The temporary STEP is an intermediate file and is not stored in the CAM project.

## Error behavior and limitations

- If Inventor, COM automation, the open-document collection, or the Inventor STEP translator is unavailable, Inventor import fails with an explicit error. No claim is made that the portable ZENTRIX package contains Autodesk Inventor.
- If the selected Inventor file is already open, its current in-memory document state is exported. Save the part or assembly in Inventor first when the on-disk version must be imported.
- For IAM, the STEP translator flattens the assembly into one triangulated surface. Component names, hierarchy, mates/constraints, suppression states as separate objects, and per-component CAM setups are not retained.
- The imported geometry is currently triangulated for display and preview CAM. A faceted mesh is not a full B-rep feature/face model and does not enable automatic CAD feature recognition.
- The live Inventor COM workflow cannot be proven on a generic GitHub Windows runner without an installed/activated Inventor license. Automated tests mock STEP export and verify safe document-ownership behavior; an actual IPT or IAM import still needs a local Windows test with Inventor.

## Automated checks

- tests/test_cad_import.py verifies surface validation and temporary STEP import lifecycle for both IPT and IAM using a mocked Inventor export.
- tests/test_inventor_bridge.py verifies normalized path matching, reuse, invisible open, ownership-only cleanup, and fail-closed behavior when the open-document collection or an item cannot be inspected.
- tests/test_inventor_bridge_integration.py exercises the full mocked COM export path for an already-open document, an import-owned document, and STEP-export failures in both cases.
