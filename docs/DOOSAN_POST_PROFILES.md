# Initial Doosan post profile catalog

Catalog metadata was checked against Autodesk's Post Library on 2026-12-24.
The two Doosan entries are stored as separate profiles because they target
different machine categories and control configurations.

| ZENTRIX profile ID | Autodesk entry | Purpose | Post version | Minimum engine |
| --- | --- | --- | ---: | ---: |
| `doosan_vmc_fanuc` | [DN Solutions (Doosan) 3/5-axis VMC (FANUC)](https://cam.autodesk.com/hsmposts?p=doosan_vmc_fanuc) | VMC milling, 3/5-axis class | 44242 | 45917 |
| `doosan_mill_turn_fanuc` | [DN Solutions (Doosan) Mill/Turn with Fanuc 0i/31i](https://cam.autodesk.com/hsmposts?p=doosan_mill-turn_fanuc) | Turning and milling on Mill/Turn; listed for Lynx and Puma families | 44253 | 45909 |

Both entries currently output the `.nc` extension in Autodesk's catalog.

## Compatibility boundary

These entries are **catalog metadata only**. ZENTRIX CAM does not execute
Autodesk CPS JavaScript, does not invoke the Autodesk post engine, does not
convert ZENTRIX toolpaths to the engine's accepted intermediate format, and
does not generate NC code from these profiles. Selecting a profile is not
approval to run a program on a machine.

The VMC entry's 3/5-axis description is not proof of simultaneous 5-axis
support on a particular machine. The Mill/Turn entry is not a universal
Doosan lathe profile: exact model, FANUC 0i/31i variant, axis layout, turret,
spindle/subspindle, C/Y-axis options, machine parameters and post properties
must be reconciled before implementation.

## Required validation before production use

1. Confirm the full machine model and installed options.
2. Confirm exact CNC control family, software revision and machine-builder
   configuration.
3. Map machine axes, rotary-axis centers/directions, spindle and turret
   configuration, tool change behavior, work offsets and machine limits.
4. Implement a documented toolpath-to-APT/NCI adapter and connect a compatible
   post engine without redistributing Autodesk binaries.
5. Compare generated NC output with approved reference programs, then verify
   simulation, limits, interlocks and safe start/end behavior on the specific
   machine.

Only after all checks pass may a machine-specific post configuration be
marked validated. Autodesk's catalog entry alone is not sufficient.
