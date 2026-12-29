# FANUC 3-axis NC generator — initial scope

ZENTRIX CAM now contains its own deterministic FANUC-style NC text generator
for supported 3-axis milling paths and validated rectangular drilling patterns.

## Supported output subset

- Metric units: G21.
- XY plane: G17.
- Absolute coordinates: G90.
- Feed per minute: G94.
- Work offset: G54 only.
- Tool change: Tn M6.
- Spindle start/stop: S... M3 and M5.
- Tool length compensation: G43 Hn and G49.
- Linear moves: G0 and G1 for milling paths.
- Direct drilling: G81.
- Full-retract peck drilling: G83 with incremental Q depth.
- Drilling-cycle return mode: G98, returning to the initial safe plane.
- Program end: M30.

The output uses a fixed, generic FANUC milling profile. It does not execute
Autodesk CPS files and is not a port of an Autodesk post.

## Deliberate restrictions

- Only the fanuc_milling profile is accepted for NC export.
- The low-level single-operation writer emits linear 2.5D milling moves. The ordered sequence writer also supports validated rectangular drilling patterns and emits G81/G83 cycles for them.
- A separate restricted turning writer accepts OD longitudinal turning, linear tapered OD passes, end-facing, limited ID boring, G75 grooving and the separately exported generic G76 thread preview. A tapered OD pass is emitted as one simultaneous linear G01 X/Z block in G18, with X in diameter mode and Z relative to G54. The desktop app asks for explicit confirmation before writing a taper-containing NC file. It can combine an ordered set of supported non-thread operations when all use the same physical turning tool and shared T/geometry offset. The sequence inserts an M05 stop, retracts axially beyond the front CAD face, moves radially outside the stock envelope, then approaches the next operation. ID boring requires a manually specified existing bore diameter; diagonal X/Z interpolation for tapered ID is deliberately rejected by the current post; parting remains unsupported.
- Mill-turn remains blocked.
- G54 is the only supported work offset.
- Rapid moves that combine Z with X/Y are rejected.
- Broken trajectories, non-finite coordinates, excessive spindle speed and
  excessive feed are rejected.
- A mandatory M00 pause and operator verification comments are emitted.
- The sequence writer emits only G81 direct-drilling and G83 full-retract
  peck-drilling cycles for validated rectangular drilling patterns. Other
  canned cycles, including tapping and boring cycles, are not emitted.
- No machine home, G53, cutter compensation, probing, rotary axes, subspindle,
  turret logic, coolant M-codes or machine-specific M-codes are emitted.

## Coordinate convention

The neutral toolpath is in model coordinates in millimetres. Before output,
the selected WCS origin is subtracted from every point. The output is therefore
relative to the selected G54 origin; the physical G54 values must be set on the
machine by the operator. Drilling-cycle Z, R and XY values are translated from
the validated path and operation parameters; G98 returns to the initial safe
plane. Confirm the exact G81/G83, Q and G98 behavior on the target control.

## Safety and validation status

This is a preview generator, not a production-approved postprocessor. The
machine's exact FANUC series, parameterization, axis travel, tool changer,
spindle direction, tool-length offset convention and safe start/end procedures
are not known by the generic profile. The NC file must be checked in a
machine-specific backplot/simulator and proven out using the machine builder's
procedures before any physical run. A successful software build does not
validate machine compatibility.

A separate generic two-axis FANUC turning preview writer is available for OD
roughing, linear tapered OD interpolation, end-facing, limited ID boring and
the documented restricted G75/G76 previews. Taper cuts use simultaneous G01
X/Z interpolation in G18 after explicit desktop confirmation. The writer can
combine multiple ordered operations only when they share one physical tool and
one T/geometry offset.
Inter-operation transitions retract beyond the stock envelope, but do not
model the chuck, jaws, turret or machine travel. It emits diameter X and
G54-relative Z, configurable tool/geometry offset numbers and mandatory
operator stops. It does not apply insert nose-radius compensation or
machine-specific turret orientation and must not be treated as production code.

Autodesk CPS execution remains a separate future integration. The local CPS
reader continues to inspect metadata only.


## NC backplot limitations

The strict backplot reader accepts only the ZENTRIX metric absolute preview
subsets. Milling supports G0/G1 and G81/G83 with G98. Turning supports G00/G01,
the generated two-block G75 grooving cycle, and the generated two-block G76
external-thread cycle when its explicit input-unit comment is present. G75 is
shown as one radial envelope at each programmed Z. G76 is shown as a radial
entry and an axial envelope at the calculated root diameter; P/Q infeed passes,
the thread helix, phase, lead-in and pull-out are not reconstructed. Arc moves,
incremental mode, inch units and other canned cycles remain unsupported.
G43/H tool length, kinematics, workholding and collisions are not applied.
The displayed path must be aligned with the same G54/WCS origin used at export.
This is not a general FANUC interpreter or a machine-specific NC simulator.
