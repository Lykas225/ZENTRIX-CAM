# Initial Doosan post profile catalog

Catalog metadata was checked against Autodesk's Post Library on 2026-12-29.
Three Doosan entries are kept separate because they target different machine
categories and control configurations. The first two have verified Autodesk
card metadata. The standalone turning card has a verified public card ID and
description, but its version/engine/extension fields are not yet confirmed.

| ZENTRIX profile ID | Autodesk entry | Purpose | Post version | Minimum engine |
| --- | --- | --- | ---: | ---: |
| `doosan_vmc_fanuc` | [DN Solutions (Doosan) 3/5-axis VMC (FANUC)](https://cam.autodesk.com/hsmposts?p=doosan_vmc_fanuc) | VMC milling, 3/5-axis class | 44242 | 45917 |
| `doosan_mill_turn_fanuc` | [DN Solutions (Doosan) Mill/Turn with Fanuc 0i/31i](https://cam.autodesk.com/hsmposts?p=doosan_mill-turn_fanuc) | Turning and milling on Mill/Turn; listed for Lynx and Puma families | 44253 | 45909 |
| `doosan_turning` | [DN Solutions (Doosan) Turning](https://cam.autodesk.com/hsmposts?p=doosan_turning) | Standalone FANUC turning; modes A/B/C | Unknown | Unknown |

Autodesk's reference documents the standalone turning post's turret values:
Turret 0 = positional turret; 101/102 = QCTP on X-/X+; 103/104 = gang
tooling on X-/X+. The direct post card is linked above, but version,
minimum engine revision and output extension are intentionally left unknown.


## What is currently executable

The catalog and the executable workflow are deliberately separate.

- **Doosan VMC:** the desktop UI has an experimental local Autodesk Post
  Engine route. It is restricted to the VMC profile, a 3-axis milling machine
  selection, a calculated XYZ toolpath, a WCS origin, a locally selected
  `post.exe`, and a locally selected `.cps` whose metadata passes the
  Doosan/VMC/FANUC and `.nc` checks. ZENTRIX combines the profile minimum
  engine revision with the selected CPS `minimumRevision` and blocks launch
  until the user enters an observed engine revision at or above that minimum.
  The script's `Version` number is not the engine revision. The user must
  confirm before external CPS JavaScript is executed.
- **Doosan Mill/Turn:** this is a catalog-only profile. The current APT
  adapter emits only a limited 3-axis `MODE/MILL` subset; it does not encode
  lathe axes, turret selection, driven-tool orientation, spindle/subspindle
  synchronization, C/Y-axis behavior or machine kinematics. The UI therefore
  blocks this profile from the VMC execution route.
- **Doosan Turning:** the separate [Autodesk card](https://cam.autodesk.com/hsmposts?p=doosan_turning)
  is now linked by its verified public card ID. Its documented properties
  include FANUC modes A/B/C and turret selections 0/101/102/103/104.
  Version, minimum engine revision and output extension remain unknown, so
  this profile remains catalog-only and is not enabled for execution.

The profile catalog's `metadata_only` status does not mean that no local
engine workflow exists. It means the catalog entry itself is not a validated,
machine-approved post. The VMC bridge is an experimental execution path and
does not change the profile's production-readiness status.


### Post Engine version gate

Autodesk publishes a post-script `Version` separately from the minimum
Post Engine revision. The selected `.cps` can also declare `minimumRevision`.
ZENTRIX reads this property statically, without executing CPS JavaScript, and
uses the stricter of the selected profile and CPS minimums. A missing or
below-minimum engine revision disables the VMC execution button.

The installed engine revision must be read from Autodesk CAM
**Help/Tutorials → About** (supported newer desktop products) or by processing
a trusted Autodesk **Dumper** post. ZENTRIX does not infer it from `post.exe`
file properties, the CPS script version, or the filename. Selecting a
different `post.exe` resets the entered revision to unknown. The entered
value is local and user-supplied; it is not cryptographic proof that the
selected executable has that revision and does not certify the CPS for a
specific machine.

## Mill/Turn machine-configuration foundation

ZENTRIX project files now use schema version 2. A schema-v1 project migrates
to v2 by adding `machine_configuration: null`; no axes, spindle arrangement,
turret layout or machine options are inferred from the catalog profile.

When the user selects Mill/Turn, the application provides a dedicated
configuration dialog for machine identity, FANUC control family/revision,
axes, spindle(s), turret(s) and installed options. The project stores this
record only when the selected machine mode is `mill_turn`.

The UI intentionally distinguishes these states:

- **Catalog Only:** only a catalog profile is selected; no machine definition
  has been entered.
- **Incomplete:** the record is structurally valid but required machine facts
  or inventory confirmations are missing.
- **Configured — Not Verified:** the entered fields pass completeness checks,
  but no independent machine/post validation has been recorded.
- **Verified for a named scope:** not offered by this milestone. It needs
  an independent evidence/reviewer workflow; data entry and software tests
  cannot establish machine kinematics or approve NC output.

Additional configuration checks:
- A turret marked as supporting driven tooling requires a separately described
  installed milling spindle. That spindle must have a known orientation and RPM
  limits before the configuration can be complete.
- If a turret indexing axis is supplied, it must reference an existing rotary
  machine axis.
- If both main and subspindles are present, synchronization capability must be
  explicitly known rather than left unset.

Mill/Turn NC remains blocked at both the Autodesk VMC bridge and generic
FANUC export entry points, even when the configuration form is complete.
The model's readiness assessment always returns
`nc_export_allowed = false`. Machine-specific NC support remains out of
scope until the exact machine/control/options, approved reference programs,
post properties and simulation/prove-out evidence are available.

## Compatibility boundary

Autodesk's VMC description includes 3/5-axis capability classes. ZENTRIX's
current APT adapter is limited to connected 3-axis XYZ linear paths and does
not establish simultaneous 5-axis support on any machine. Likewise, the
Mill/Turn entry is not a universal Doosan lathe profile: exact model, FANUC
0i/31i variant, axis layout, turret, spindle/subspindle, C/Y-axis options,
machine parameters and post properties must be reconciled before implementation.

A selected Autodesk CPS file is external executable JavaScript. The
application inspects basic metadata without evaluating it, checks the file
hash immediately before launch, runs the selected engine without shell
expansion, and rejects failed or empty output. These controls reduce execution
risk; they do not certify the resulting NC program.

## Required validation before production use

1. Confirm the full machine model and installed options.
2. Confirm exact CNC control family, software revision and machine-builder
   configuration.
3. Map machine axes, rotary-axis centers/directions, spindle and turret
   configuration, tool change behavior, work offsets and machine limits.
4. Implement a documented toolpath-to-APT/NCI adapter for the target machine
   category and connect a compatible post engine without redistributing
   Autodesk binaries.
5. Compare generated NC output with approved reference programs, then verify
   simulation, limits, interlocks and safe start/end behavior on the specific
   machine.

Only after all checks pass may a machine-specific post configuration be
marked validated. Autodesk's catalog entry, a successful engine exit code or
a successful portable build is not sufficient.
