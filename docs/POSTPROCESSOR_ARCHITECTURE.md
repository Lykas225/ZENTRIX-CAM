# Autodesk CPS integration in ZENTRIX CAM

## Current support boundary

ZENTRIX CAM can import a local Autodesk `.cps` file and inspect its descriptive
metadata without evaluating JavaScript. The selected file path, vendor, output
extension, revision field and SHA-256 fingerprint are stored in the `.zcam`
project. An experimental execution path exists only for the 3-axis Doosan VMC
profile: it uses a limited ISO APT adapter and a user-supplied local Autodesk
Post Engine, and runs the selected CPS only after explicit user confirmation.
Doosan Turning and Mill/Turn are not executable through this bridge.

## Why an adapter is required

Autodesk documents the command-line form as:

```text
post config.cps intermediate.cnc
```

The Autodesk post engine accepts CNC, APT and NCI intermediate formats. Autodesk
community guidance states that the binary CNC intermediate format has no public
format specification. Therefore ZENTRIX CAM must not invent CNC records or
pretend that an arbitrary ZENTRIX toolpath JSON file is a valid Autodesk input.

## Production integration requirements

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

## Production validation boundary

The experimental Doosan VMC bridge is restricted to connected 3-axis XYZ
linear paths; it is not a validated 5-axis post and does not approve any
machine configuration. Do not mark a profile as production-ready solely
because the CPS file loads or the post engine exits successfully. Machine
kinematics, cycles, M-codes, tool changes, offsets, work offsets, safe
start/end blocks and limits must be validated for the specific CNC machine
and control configuration.


## Native ZENTRIX FANUC preview writer

A separate native FANUC 3-axis preview writer is implemented for the current
face-raster trajectory. It is intentionally not described as an Autodesk
post-engine integration. It emits only a limited set of generic FANUC milling
commands and is blocked for lathe, mill-turn and non-generic FANUC profiles.
It must not be used as a production post until validated against an exact
machine/control configuration, backplot and prove-out.


## Initial ISO APT adapter and local engine runner

ZENTRIX now has a deliberately limited 3-axis APT writer and a separate
launcher for a user-selected local Autodesk Post Engine. The writer emits the
basic ISO APT record subset used by the Autodesk sample: MODE/MILL, PARTNO,
UNITS/MM, MULTAX/OFF, CUTTER, LOADTL, SPINDL, RAPID, FEDRAT, GOTO, END and
FINI. It accepts only connected XYZ linear moves, one supported tool and one
milling machine. The writer is not a general APT postprocessor and does not
create Autodesk's proprietary CNC intermediate format.

The runner invokes a local Windows \`post.exe\` using an argument array and
\`shell=False\`; it does not bundle or download Autodesk binaries. The caller
must obtain explicit user consent before executing the selected CPS JavaScript.
The runner accepts output only when the engine exits with code zero, a
non-empty file with the CPS-declared extension is present, and no \`.failed\`
file or error marker is reported. It refuses to overwrite an existing output.

This is the first execution adapter milestone, not proof of Doosan compatibility.
The engine version, exact Doosan model/control options, post properties,
tool-change blocks, offsets, safe start/end behavior and reference NC output
still require machine-specific validation. The Doosan Mill/Turn profile remains
blocked: this APT writer does not handle rotary axes, spindle synchronization,
turret logic or mill-turn kinematics.

## Doosan VMC desktop bridge

The desktop UI exposes the experimental APT runner only for the 3-axis
`doosan_vmc_fanuc` profile. It requires a local existing `post.exe`, an
existing `.cps` whose static metadata identifies Doosan VMC FANUC and
declares `.nc` output, plus a calculated milling path and WCS origin.
The selected CPS is checked against its previously inspected SHA-256 directly
before launch. A separate confirmation dialog is mandatory because CPS is
external JavaScript. Doosan Mill/Turn remains disabled. Successful engine
completion is not machine compatibility or production approval.
