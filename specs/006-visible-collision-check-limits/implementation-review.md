# Implementation review — visible collision-check limitations

## Requirement review

| Requirement | Implementation | Evidence |
|---|---|---|
| Visible warnings for a clear report | Limitations block appended to result text | Passed in UI regression tests in Linux full run 52490043432 (779 passed). |
| Visible warnings for issue-found report | Limitations block appended after issue list | Passed in UI regression tests in Linux full run 52490043432. |
| Neutral clear-state style | Green style removed | Passed in UI regression tests in Linux full run 52490043432. |
| Red collision state preserved | Existing red style retained | Code review; regression suite passed. |
| Full warnings tooltip preserved | Tooltip assignment retained | Code review; regression suite passed. |
| No change to collision geometry or NC gate | No changes to collision_validation or post code | Diff review; full regression suite passed. |
| UI tests | Clear and issue-found Qt tests added | Passed in Linux full run 52490043432. |

## Known limitations

No improvement to the underlying collision model is claimed. Turning collision checks remain conservative AABB checks around a spherical tool envelope and only cover user-entered fixture boxes. They do not model machine kinematics, turret transforms, chuck/jaws, tailstock/subspindle, or continuous swept volumes.

## CI evidence

- Verified main commit: `03cc17b87f39377a90175bb027669f870c228e84`.
- Linux: 779 passed — [run 52490043432](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043432).
- CodeQL: passed — [run 52490043485](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043485).
- Windows Portable: passed CAM core tests, GUI startup probes, PyInstaller, ZIP verification and packaged EXE smoke-test — [run 52490043430](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043430).
- Artifact: `ZENTRIX_CAM_Windows11_Portable`, ID `18132385905`, size 195,552,963 bytes, retained until 2027-01-28.

CI validates application code and packaging only; no machine-specific collision model is certified.
