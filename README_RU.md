# ZENTRIX CAM — Windows 11 Portable

ZENTRIX CAM is an actively developed desktop CAM project. It is not a finished or production-certified CAM system.

## Current functionality

- PySide6 desktop interface with a Fusion-inspired project browser, 3D model viewport, operation history and parameter panel.
- Import of STL, STEP/STP and IGES/IGS geometry.
- Experimental Inventor IPT conversion through Autodesk Inventor automation installed on the same PC. Native IAM assembly import is not implemented yet.
- Rectangular and cylindrical stock envelopes, basic WCS/G54 origin placement.
- Tool, material and machine preset catalogues with estimated cutting data.
- 3-axis facing preview.
- Dimensioned 2.5D previews for rectangular and circular pockets, external/internal rounded-rectangle contours, straight slots plus rectangular and circular PCD drilling patterns.
- CAM project save/open in the versioned .zcam format, including fixture and imported 3D-obstacle references.
- External CAD models, 3D obstacles and selected postprocessor files are copied into an adjacent `<project>_assets` folder when saving, so the project folder can be moved as a unit.
- Preliminary collision checks against axis-aligned fixture boxes and imported 3D mesh obstacles, using simplified cutter/holder envelopes. Mesh checks automatically cap pose spacing at 0.25 mm or half the smaller tool/holder radius, even if a coarser step is requested.
- Multi-pass OD longitudinal-turning and ID boring previews with optional separate radial finish allowance and finishing feed, plus single- and multi-position radial OD-grooving, single-pass end-facing, external ISO metric 60° threading, full-length OD taper and single-plunge OD parting previews for cylindrical stock. ID boring requires a user-specified pre-bored hole. Grooving and parting require dedicated GROOVING/PARTING inserts whose stored cutting widths match the programmed groove/parting width. Threading uses the basic external radial depth approximation 0.613435 × pitch and a separate THREADING insert whose stored nominal pitch must match the programmed pitch; a generic 16ER 1.5 ISO insert preset is included. Thread preview lines are axial pass envelopes, not a phase-locked helical path. Parting uses one radial plunge to X0; detached-part support and catching are not modelled. Custom turning insert/holder library and per-tool RPM/feed limits are supported.
- A generic two-axis FANUC turning NC preview for OD, facing, limited ID boring, multi-position OD grooving using separate two-block G75 cycles, external ISO metric 60° threads using a generic two-block G76 format, full-length OD tapers using diagonal G01 X/Z moves and single-plunge OD parting using a direct G01 move to X0. G75 requires a matching GROOVING insert; G76 requires a THREADING insert and an explicit CNC input increment for integer P/Q addresses; parting requires a matching PARTING insert. Thread G76 and parting are exported separately from multi-operation sequences. Multiple non-thread/non-parting ordered operations can be combined only when they use the same physical turning tool and shared T/geometry offset; transitions retract beyond the stock envelope. Diameter X, G54 Z and mandatory M00 pauses are emitted. It remains a non-production preview.
- Generic FANUC-style 3-axis milling NC preview: linear G0/G1 for milling paths, G81 for direct drilling and G83 with full retract for manually configured peck drilling. Drilling cycles use G98 return to the initial safe plane and are checked against the saved rectangular or circular PCD pattern and calculated toolpath before export. These are limited generic cycle formats, not machine-verified postprocessors.
- Discrete height-field display of remaining rectangular stock for flat-end-mill facing, pocket and slot previews, plus rectangular and circular PCD drilling-pattern previews using an idealized conical drill tip; the included angle is configurable per drilling operation (118° by default). An axisymmetric radial/axial remaining-stock profile is available for OD, facing, ID, taper and grooving previews; parting adds a discrete zero-area band at the selected cut-off width and must be the final lathe operation. None is a full B-rep stock-removal or machine simulation.

## Important limits

The current operations are previews based on manually entered dimensions. They do not recognize pockets, holes or boundaries from the CAD solid. The milling height-field is a raster approximation of the upper surface for a flat end mill; the drilling preview approximates the tip as an ideal cone using the angle saved in each drilling operation (118° for older projects without this setting) and does not model the real drill point, chisel edge, flutes or chip evacuation. The lathe display is an axisymmetric profile sampled along Z and assumes the manually entered pre-bore. It does not subtract the CAD solid, represent vertical faces or undercuts. The turning profile does not model insert nose radius or actual tool/holder swept volumes. Collision checks are preliminary: fixture boxes use axis-aligned bounds; imported 3D obstacles are checked against discretely sampled tool/holder meshes along linear moves. The mesh sampling can still miss collisions between sample positions despite its automatic spacing cap, and neither method is a continuous swept-volume or full machine simulation. There is no verified solid stock-removal simulation, machine kinematics model, CAD contour recognition, automatic corner cleanup, automatic peck-depth optimisation, finishing or mill-turn strategy. The current turning paths include multi-pass OD longitudinal roughing and ID boring with optional separate radial finish passes and independently configured finish feeds, single-pass end-facing, a manually dimensioned OD radial-grooving preview, an external ISO metric 60° threading preview based on a basic radial depth approximation and a multi-pass straight OD taper preview between the two CAD end faces and a manually positioned OD parting preview with a full-width cut-off band. Finish allowances are radial; insert nose-radius compensation is not applied. The G75 preview supports repeated OD grooves at configured Z positions, each emitted as a separate two-block cycle: the Z and Q addresses are omitted, P is converted to integer increments using the explicitly selected CNC input increment, and the tool is not nose-radius compensated. The G01 taper preview emits one diagonal X/Z move per radial pass over the full CAD axial length, with feed entry and exit moves on the two CAD end faces and rapid axial moves outside the stock envelope. The G76 preview emits a generic two-block external-thread cycle and assumes radial P/Q increments in the explicitly selected input unit; controller dialect, P/Q interpretation, thread lead-in and pull-out must be checked against the exact control manual. Its material preview is axisymmetric at the theoretical root diameter and does not model a real helical thread surface, pitch phase, lead-in chamfer, runout, tolerance class or insert nose geometry. The multi-position groove preview uses manually entered positions and an idealised radial centreline; peck-depth optimisation, actual insert/holder side clearance and collision envelopes are not modelled. The parting preview creates a zero-area band of the programmed blade width at the selected axial position and allows X0 only for that dedicated single plunge; part catching, support, spindle bar-end projection and the falling part are not modelled. The preview is not a continuous stock-removal or collision simulation. ID boring assumes an existing hole entered manually. A multi-operation FANUC preview is restricted to a shared physical tool and offset; different tools must be exported separately. They do not compensate insert nose radius or simulate the holder, turret, chuck or tailstock. The rounded-rectangle contour preview applies cutter-radius offset in software and linearizes corner arcs; it is not a general arbitrary-profile offset engine. Machine and material presets are initial estimates, not validated cutting recipes.

The FANUC output is a generic limited dialect and is **not verified for any particular FANUC or Doosan machine**. It is not approved to run on a real machine. Before any future production release, each machine-specific post must be validated against its exact model, controller options, offsets, tooling, fixtures and a trusted CNC simulator.

## Build a portable Windows application

The project uses GitHub Actions to build on a hosted Windows runner. No Python installation or administrator rights are required on the user's PC.

1. Open the repository's **Actions** tab.
2. Select **Build ZENTRIX CAM Portable** and run it, or open the latest push-triggered run.
3. When the workflow succeeds, open its artifacts.
4. Download `ZENTRIX_CAM_Windows11_Portable`.
5. Extract the ZIP with Windows Explorer and run `ZENTRIX_CAM.exe`.

The artifact is temporary and has a limited retention period. Rebuild from the latest `development` branch to get the newest working version.

## Local development

Use Python 3.11 x64 and install the pinned packages from `requirements.txt`, then run:

```powershell
python -m pytest -q
python -m zentrix_cam.main
```

The Windows executable is generated separately by the GitHub Actions workflow.


## NC backplot preview

The built-in backplot loader reads only the limited ZENTRIX XYZ preview dialect:
absolute metric G0/G1 moves and G81/G83 drilling cycles with G98 return. It
rejects arcs, incremental coordinates, inch mode, other canned cycles and
unknown addresses instead of guessing. G83 is expanded into an idealized
full-retract-to-R visualization. Tool-length H offsets, machine kinematics,
fixtures and collisions are not modelled. For visual alignment with the CAD
part, select the same WCS origin that was used when the NC file was exported.
This is a text-path visualization, not a controller simulator or a safety
certificate.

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
