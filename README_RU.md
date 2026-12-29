# ZENTRIX CAM — Windows 11 Portable

ZENTRIX CAM is an actively developed desktop CAM project. It is not a finished or production-certified CAM system.

## Current functionality

- PySide6 desktop interface with a Fusion-inspired project browser, 3D model viewport, operation history and parameter panel.
- Import of STL, STEP/STP and IGES/IGS geometry.
- Experimental Inventor IPT part and IAM assembly import through Autodesk Inventor automation installed and activated on the same Windows PC. An optional external FreeCAD Portable + user-installed InventorLoader route is also available for IPT parts only; the GPL-2.0 add-on is not bundled, its FreeCAD-version compatibility is not guaranteed, and IAM still needs the Inventor COM bridge. Both routes convert through a temporary STEP copy; IAM is flattened to one mesh and is preview-only; its stock/toolpath/NC actions are blocked.
- Rectangular and cylindrical stock envelopes, basic WCS/G54 origin placement.
- Tool, material and machine preset catalogues with estimated cutting data.
- 3-axis facing preview.
- Dimensioned 2.5D previews for rectangular and circular pockets, external/internal rounded-rectangle and circular contours with software cutter-radius offset, straight slots, and rectangular/circular PCD drilling patterns. Circular-contour and circular-pocket helical entries are limited to a calculated ramp slope of 3° using the actual chordal path. The generic toolpath validator independently rejects any linear cutting move with simultaneous XY/Z motion above 3°.
- Experimental 3-axis Z-level roughing preview from a closed triangle mesh, using a sampled upper-surface envelope, configurable XY grid, stepover, stepdown and stock-to-leave. It is preview-only and blocked from FANUC and Autodesk NC export.
- CAM project save/open in the versioned .zcam format, including fixture and imported 3D-obstacle references.
- Portable user tool libraries in versioned UTF-8 .ztlib files: export and import custom milling tools and turning inserts/holders. Import validates both tool groups before changing the project, rejects built-in/existing ID and case-insensitive name conflicts, and never overwrites built-in tool presets.
- Experimental Doosan Mill/Turn machine-configuration foundation in `.zcam` schema v2: exact machine/controller/options, axes, main/sub/milling spindles and turrets. It records configuration data only; it does not add Mill/Turn machining strategies or machine kinematics, and NC output remains blocked in every readiness state.
- External CAD models, 3D obstacles and selected postprocessor files are copied into an adjacent `<project>_assets` folder when saving, so the project folder can be moved as a unit.
- Preliminary collision checks against axis-aligned fixture boxes and imported 3D mesh obstacles, using simplified cutter/holder envelopes. Mesh checks automatically cap pose spacing at 0.25 mm or half the smaller tool/holder radius, even if a coarser step is requested. Before calculation, ZENTRIX limits mesh checking to 100,000 sampled poses and 200,000 worst-case cutter/holder-to-obstacle tests; requests above the budget are rejected instead of silently reducing sampling density. The collision result visibly lists its coverage and geometry limitations; a clear result means only that no issue was found in the entered simplified model, not that the machine setup is safe.
- Multi-pass OD longitudinal-turning and tapered OD previews between independently specified front/rear stock-face diameters, with optional radial finish allowance and finishing feed; tapered paths can be exported by the limited generic FANUC turning preview as simultaneous linear G01 X/Z moves after an explicit confirmation. This output is still unverified for a specific machine/controller and must be checked in a machine-specific simulator. Also includes ID boring previews with optional separate radial finish allowance and finishing feed, plus single- and multi-position radial OD-grooving, single-pass end-facing, preview-only OD parting with separate connected mesh shells across the cutoff gap and external ISO metric 60° threading for cylindrical stock. ID boring requires a user-specified pre-bored hole. Grooving requires a GROOVING insert whose cutting width matches the programmed groove width. Parting requires a dedicated PARTING insert whose stored cutting width defines the axial cut band; its preview does not create separate part bodies and has no NC export. Threading uses the basic external radial depth approximation 0.613435 × pitch and a separate THREADING insert whose nominal pitch must match the programmed pitch; a generic 16ER 1.5 ISO insert preset is included. Thread preview lines are axial pass envelopes, not a phase-locked helical path. Custom turning insert/holder library and per-tool RPM/feed limits are supported. Linear tapered ID boring between the bore entrance and end-of-depth diameters is a geometry preview only; diagonal ID paths are blocked from the current FANUC post, which allows simultaneous X/Z only for OD.
- A generic two-axis FANUC turning NC preview for OD, facing, limited ID boring, multi-position OD grooving using separate two-block G75 cycles, and external ISO metric 60° threads using a generic two-block G76 format. G75 requires a matching GROOVING insert; G76 requires a THREADING insert and an explicit CNC input increment for integer P/Q addresses. Thread G76 is exported separately. Multiple non-thread ordered operations can be combined only when they use the same physical turning tool and shared T/geometry offset; transitions retract beyond the stock envelope. Diameter X, G54 Z and mandatory M00 pauses are emitted. It remains a non-production preview.
- Generic FANUC-style 3-axis milling NC preview: linear G0/G1 for milling paths, G81 for direct drilling and G83 with full retract for manually configured peck drilling. Drilling cycles use G98 return to the initial safe plane and are checked against the saved rectangular or circular PCD pattern and calculated toolpath before export. These are limited generic cycle formats, not machine-verified postprocessors.
- Discrete height-field display of remaining rectangular stock for flat-end-mill facing, pocket and slot previews, plus rectangular and circular PCD drilling-pattern previews using an idealized conical drill tip; the included angle is configurable per drilling operation (118° by default). An axisymmetric radial/axial remaining-stock profile is available for OD, facing and ID turning previews, including linear tapered OD/ID passes interpolated along Z. It remains a sampled profile approximation, not a full B-rep stock-removal or machine simulation.

## CAD import requirements

STEP/STP and IGES/IGS units are read from the exchange file and normalized to
millimeters by Open CASCADE. Inventor IPT/IAM files use the same temporary STEP
route and are also normalized to millimeters. The manual unit selector is used
only for STL, because STL does not carry a reliable unit declaration. Older
saved projects that applied an extra inch multiplier to STEP/IGES/Inventor
obstacles are corrected to the normalized millimeter scale when reopened.

Inventor IPT part and IAM assembly import can use Autodesk Inventor automation
installed and activated on the same Windows PC. The original file is not
modified; a temporary STEP copy is triangulated and removed. An already-open
Inventor document is reused and left open.

For individual IPT parts only, the File menu can also configure an optional
FreeCAD Portable executable and a separately installed InventorLoader add-on.
ZENTRIX does not bundle FreeCAD or the GPL-2.0 add-on, and does not copy its
source. InventorLoader is an older third-party add-on; compatibility with a
particular FreeCAD release must be checked by the user. It supports IPT parts,
not IAM assemblies, and does not export back to IPT. The bridge invokes its
STEP-conversion route in a separate FreeCAD GUI process and converts that
temporary STEP through Open CASCADE. Only configure an add-on copy you trust.
A failed or timed-out conversion is reported; ZENTRIX does not silently switch
to another route.

IAM remains on the Autodesk Inventor COM bridge. Its geometry is flattened
into one triangulated mesh: component hierarchy, mates/constraints and
per-component CAM setups are not preserved. The top-level IAM is preview-only:
stock and toolpath calculation, FANUC export and Autodesk Post Engine execution
are blocked for the assembly; load the individual component to machine it.
STEP/STL/IGES import remains independent of both external Inventor paths.

## Important limits

The Doosan Mill/Turn editor is a configuration foundation, not a machining mode. It distinguishes Catalog Only, Incomplete and Configured — Not Verified. There is no self-assignable Verified state; external evidence and reviewer validation remain separate. A complete form does not enable Mill/Turn NC. IAM assemblies are flattened preview meshes, not component-aware machining projects.

The current operations are previews based on manually entered dimensions. They do not recognize pockets, holes or boundaries from the CAD solid. The experimental 3D Z-level feature samples only the upper surface of a closed mesh; it is not a continuous cutter sweep and cannot represent undercuts, hidden cavities or backside surfaces, or guarantee that every local peak between grid nodes is detected. The milling height-field is a raster approximation of the upper surface for a flat end mill; the drilling preview approximates the tip as an ideal cone using the angle saved in each drilling operation (118° for older projects without this setting) and does not model the real drill point, chisel edge, flutes or chip evacuation. The lathe display is an axisymmetric profile sampled along Z and assumes the manually entered pre-bore. It does not subtract the CAD solid, represent vertical faces or undercuts. The turning profile does not model insert nose radius or actual tool/holder swept volumes. Collision checks are preliminary: fixture boxes use axis-aligned bounds; imported 3D obstacles are checked against discretely sampled tool/holder meshes along linear moves. The mesh sampling can still miss collisions between sample positions despite its automatic spacing cap, and neither method is a continuous swept-volume or full machine simulation. There is no verified solid stock-removal simulation, machine kinematics model, CAD contour recognition, automatic corner cleanup, automatic peck-depth optimisation, finishing or mill-turn strategy. The current turning paths include multi-pass OD longitudinal roughing and ID boring with optional separate radial finish passes and independently configured finish feeds, single-pass end-facing, single- and multi-position OD radial-grooving, preview-only OD parting and external metric thread preview. Finish allowances are radial; insert nose-radius compensation is not applied. The G75 preview supports single- and multi-position OD grooves: the Z and Q addresses are omitted, P is converted to integer increments using the explicitly selected CNC input increment, and the tool is not nose-radius compensated. Parting is only a radial preview to the centreline: the separated part is not modelled as a second body, and its FANUC NC export is deliberately blocked. Actual insert/holder side clearance and collision envelopes are not modelled. ID boring assumes an existing hole entered manually. A multi-operation FANUC preview is restricted to a shared physical tool and offset; different tools must be exported separately. They do not compensate insert nose radius or simulate the holder, turret, chuck or tailstock. The rounded-rectangle contour preview applies cutter-radius offset in software and linearizes corner arcs; it is not a general arbitrary-profile offset engine. Circular contour helical entry follows a continuous one-turn linear ramp per depth step and then a separate full-depth lap. The 3° ceiling is a software geometry guard, not a manufacturer-approved tool limit; confirm the selected cutter's ramping capability before use. Older projects continue to restore vertical entry. Machine and material presets are initial estimates, not validated cutting recipes.

The FANUC output is a generic limited dialect and is **not verified for any particular FANUC or Doosan machine**. It is not approved to run on a real machine. Before any future production release, each machine-specific post must be validated against its exact model, controller options, offsets, tooling, fixtures and a trusted CNC simulator.

## Build a portable Windows application

The project uses GitHub Actions to build on a hosted Windows runner. No Python installation or administrator rights are required on the user's PC.

1. Open the repository's **Actions** tab.
2. Select **Build ZENTRIX CAM Portable** and run it, or open the latest push-triggered run.
3. When the workflow succeeds, open its artifacts.
4. Download `ZENTRIX_CAM_Windows11_Portable`.
5. Extract the ZIP with Windows Explorer and run `ZENTRIX_CAM.exe`.

The artifact is temporary and has a limited retention period. Rebuild from the latest `main` branch to get the newest version.

## Local development

Use Python 3.11 x64 and install the pinned packages from `requirements.txt`, then run:

```powershell
python -m pytest -q
python -m zentrix_cam.main
```

The Windows executable is generated separately by the GitHub Actions workflow.


## NC backplot preview

The built-in backplot loader reads the limited ZENTRIX milling dialect (absolute
metric G0/G1 and G81/G83 with G98) and a separate two-axis FANUC turning dialect
(G00/G01 in G21/G18/G90/G98/G54; X is interpreted as diameter and displayed as
one radial side X/2). It also reads only the generated two-block G75/G76
variants: G75 is shown as a radial envelope at each programmed Z, while G76 is
shown as a radial entry plus an axial envelope at the calculated thread-root
diameter. G75 peck/retract motion and G76 thread helix, phase, infeed passes and
pull-out are not reconstructed. The G76 input-unit comment must be present.
It rejects arcs, incremental coordinates, inch mode, unknown addresses and
other unsupported cycles instead of guessing. Tool-length H offsets, tool
nose compensation, machine kinematics, fixtures and collisions are not
modelled. For visual alignment with the CAD part, select the same WCS origin
that was used when the NC file was exported. This is a text-path visualization,
not a controller simulator or a safety certificate.

## Экспериментальный запуск Doosan VMC через Autodesk Post Engine

Для профиля Doosan VMC добавлен ограниченный путь APT: пользователь выбирает
локальные `post.exe` и `.cps`. Кнопка доступна только при 3-осевом режиме
фрезерования, подходящих статических метаданных Doosan/VMC/FANUC, расширении
`.nc`, существующих файлах движка и постпроцессора, а также рассчитанной
траектории и WCS. Перед запуском CPS показывается отдельное подтверждение:
`.cps` является внешним JavaScript-кодом. Хеш выбранного CPS сверяется
непосредственно перед запуском. Doosan Mill/Turn остаётся заблокированным.
Даже успешно созданный NC не проверен на конкретной модели станка и требует
независимой проверки/симуляции.
