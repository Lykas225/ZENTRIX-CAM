# Implementation review — visible collision-check limitations

## Requirement review

| Requirement | Implementation | Evidence |
|---|---|---|
| Visible warnings for a clear report | Limitations block appended to result text | Passed in UI regression test |
| Visible warnings for issue-found report | Limitations block appended after issue list | Passed in UI regression test |
| Neutral clear-state style | Green style removed | Passed in UI regression test |
| Red collision state preserved | Existing red style retained | Code review |
| Full warnings tooltip preserved | Tooltip assignment retained | Code review |
| No change to collision geometry or NC gate | No changes to collision_validation or post code | Diff review |
| UI tests | Clear and issue-found Qt tests added | Pending CI |

## Known limitations

No improvement to the underlying collision model is claimed. Turning collision checks remain conservative AABB checks around a spherical tool envelope and only cover user-entered fixture boxes. They do not model machine kinematics, turret transforms, chuck/jaws, tailstock/subspindle, or continuous swept volumes.

## CI evidence

- Verified main commit: 654b9a649bf919c4a8307d6c0fa55248eb49c312.
- Linux: 757 passed in 7.63 s — https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52488478195
- CodeQL: passed — https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52488477909
- Windows Portable: passed, including CAM core tests, GUI startup probes, PyInstaller, ZIP verification and packaged EXE smoke-test — https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52488477923
- Artifact: ZENTRIX_CAM_Windows11_Portable, ID 18130402683, size 195543118 bytes, SHA-256 282d4c1a863ccfc43db1f92cdc9d4b73da43e396e862d44939f81c29f2f3023d.

CI validates application code and packaging only; no machine-specific collision model is certified.
