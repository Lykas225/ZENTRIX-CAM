# ZENTRIX CAM — CNC post profile catalog

This catalog records Autodesk Post Library entries by machine category.
The source is Autodesk's current Post Processor Library reference:
https://help.autodesk.com/cloudhelp/ENU/Fusion-CAM/files/MFG-POST-PROCESSOR-LIBRARY-REF.htm

Directly checked Autodesk cards include version, minimum engine and output
extension. For entries that are only documented in Autodesk's reference,
unknown card fields are left blank in code rather than inferred from a name.

## Milling

- Doosan VMC with FANUC (3/5-axis class)
- Generic FANUC milling, FANUC with G91, FANUC Inspection
- HAAS Next Generation Control
- Siemens SINUMERIK 840D
- Mazak, OKUMA
- DMG MORI CMX with FANUC
- FANUC ROBODRILL
- Matsuura 5-axis base post with FANUC
- Heidenhain, HURCO, Mitsubishi, SYNTEC, FAGOR families

## Turning

- FANUC Turning
- [DN Solutions (Doosan) Turning](https://cam.autodesk.com/hsmposts?p=doosan_turning) — FANUC modes A/B/C; turret variants in Autodesk reference.
- Mazak Turning, OKUMA Turning
- HAAS Turning, Siemens Turning, HURCO Turning, GSK 988T Turning

## Mill-Turn / Turn-Mill

- DN Solutions (Doosan) Mill/Turn with FANUC 0i/31i
- Siemens Mill-Turn
- OKUMA LB3000 with OSP-300
- Tsugami MO8SY/MO6SY with FANUC 0i
- Brother Speedio M Series
- DMG MORI NLX
- Nakamura with FANUC
- Mazak INTEGREX i-200
- Hwacheon Hi-TECH 230AL with FANUC
- Takisawa TS-4000YS with FANUC
- Samsung Mill/Turn with FANUC

## Verified Doosan card metadata snapshot — 2026-12-29

The following values were read from the linked Autodesk cards on this date:

| Autodesk post ID | Purpose | Post version | Minimum engine | Extension |
|---|---|---:|---:|---|
| doosan_vmc_fanuc | FANUC VMC, 3/5-axis class | 44242 | 45917 | .nc |
| doosan_mill-turn_fanuc | FANUC 0i/31i Mill/Turn | 44253 | 45909 | .nc |
| doosan_turning | FANUC turning | not confirmed | not confirmed | not confirmed |

The VMC card describes a DN Solutions (Doosan) 3/5-axis VMC post. ZENTRIX's
experimental adapter remains restricted to connected 3-axis XYZ linear paths;
the card's 3/5-axis description does not enable simultaneous 5-axis output.

The Mill/Turn card describes a DN Solutions (Doosan) lathe post with Mill/Turn
support for Lynx and Puma families. Autodesk's support article also explains
that some generic posts expose a gotSecondarySpindle property: when enabled,
the post activates primary/secondary spindle logic, and the secondary spindle
must be selected in a separate CAM setup. This is a post property, not evidence
that a particular Doosan has the option installed or that its spindle transfer
and synchronization are correct. ZENTRIX keeps the Mill/Turn route catalog-only.

The standalone Doosan Turning card ID is verified, but a current version,
minimum engine revision and output extension could not be independently
confirmed from the available card metadata. Those fields remain unknown in the
profile and must not be inferred from the VMC or Mill/Turn entries.

## What the status means

Every item is **catalog metadata only**. Confirmed Doosan cards link to their
individual Autodesk pages. The standalone Doosan Turning page ID is verified,
but its version, minimum engine revision and output extension remain unknown.
Other profiles may still link only to the official reference where card
identifiers or metadata have not been independently confirmed.

The profile entries remain catalog metadata; selecting a profile does not by
itself launch a post or approve NC output. A narrow experimental exception is
the Doosan VMC bridge: the desktop UI can pass a connected 3-axis XYZ milling
path through a limited ISO APT adapter to a user-supplied local Autodesk Post
Engine and a locally selected .cps file. It requires static Doosan/VMC/FANUC
metadata, .nc output, a satisfied engine-revision gate, and explicit user
confirmation immediately before the external JavaScript runs. The selected
CPS hash is checked again before launch. This does not support simultaneous
5-axis moves despite the Autodesk card's 3/5-axis class description.

Doosan Turning and Doosan Mill/Turn remain catalog-only: no corresponding
turning or multi-axis APT adapter is implemented. No catalog entry is
production-ready, and a successful VMC engine run does not establish
compatibility with a particular machine.

Autodesk states that standard posts in this library are intended for Fusion,
HSMWorks and Inventor CAM, and that use is governed by Autodesk's License and
Services Agreement. Any ZENTRIX integration therefore needs a separately
validated adapter, a permitted engine workflow, exact machine kinematics,
controller options, and NC verification before a production status is possible.

## Validation gate

Before a profile can be marked production-ready, validate:
1. Machine model, CNC family/software revision and installed options.
2. Axis layout, rotary centers/directions, spindle/subspindle, turret and tooling.
3. Tool-change, offsets, safe start/end, M-codes, coolant and rigid tapping cycles.
4. Supported APT/NCI intermediate records and the exact post-engine version.
5. Golden NC test files, machine simulation, travel limits, collision checks and
   controlled prove-out under the machine builder's procedures.
