# Autodesk CPS integration in ZENTRIX CAM

## Current support boundary

ZENTRIX CAM can import a local Autodesk `.cps` file and read its descriptive
metadata without executing JavaScript. The selected file path, vendor, output
extension, revision field and SHA-256 fingerprint are stored in the `.zcam`
project. The application does **not** execute the CPS script or generate NC
code through it yet.

## Why an adapter is required

Autodesk documents the command-line form as:

```text
post config.cps intermediate.cnc
```

The Autodesk post engine accepts CNC, APT and NCI intermediate formats. Autodesk
community guidance states that the binary CNC intermediate format has no public
format specification. Therefore ZENTRIX CAM must not invent CNC records or
pretend that an arbitrary ZENTRIX toolpath JSON file is a valid Autodesk input.

## Planned integration boundary

1. Keep toolpaths in a controller-neutral ZENTRIX event model.
2. Implement a documented, versioned ZENTRIX-to-APT/NCI adapter only after
   validating the required subset with Autodesk's post engine.
3. Detect the Autodesk post executable on a user's machine; do not bundle
   Autodesk binaries in the portable ZENTRIX installer.
4. Execute a selected CPS only after user confirmation, record the engine
   version, CPS hash, machine profile and post properties, and capture all
   diagnostics.
5. Verify the resulting NC file against golden reference programs and a
   machine-specific simulation before marking a post configuration as approved.

## CPS source handling

- Imported CPS files are treated as user-supplied scripts.
- Metadata extraction is static and never evaluates JavaScript.
- The CPS file is referenced by path and hash; it is not copied into the
  ZENTRIX repository or redistributed by default.
- Before redistribution or modification, check the exact license terms and
  notices accompanying that CPS file. Autodesk's Post Library says use is
  governed by the Autodesk License and Services Agreement.
- Autodesk's Post Library states its standard posts are intended for Fusion,
  HSMWorks and Inventor CAM. ZENTRIX integration is a separate compatibility
  task, not an Autodesk-supported workflow.

## First target

The first target is a 3-axis FANUC milling post profile. Do not mark a profile
as production-ready solely because the CPS file loads or the post engine exits
successfully. Machine kinematics, cycles, M-codes, tool changes, offsets,
work offsets, safe start/end blocks and limits must be validated for the
specific CNC machine and control configuration.


## Native ZENTRIX FANUC preview writer

A separate native FANUC 3-axis preview writer is implemented for the current
face-raster trajectory. It is intentionally not described as an Autodesk
post-engine integration. It emits only a limited set of generic FANUC milling
commands and is blocked for lathe, mill-turn and non-generic FANUC profiles.
It must not be used as a production post until validated against an exact
machine/control configuration, backplot and prove-out.
