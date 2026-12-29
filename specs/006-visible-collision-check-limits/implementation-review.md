# Implementation review — visible collision-check limitations

## Requirement review

| Requirement | Implementation | Evidence |
|---|---|---|
| Visible warnings for a clear report | Limitations block appended to result text | Pending CI |
| Visible warnings for issue-found report | Limitations block appended after issue list | Pending CI |
| Neutral clear-state style | Green style removed | Pending CI |
| Red collision state preserved | Existing red style retained | Code review |
| Full warnings tooltip preserved | Tooltip assignment retained | Code review |
| No change to collision geometry or NC gate | No changes to collision_validation or post code | Diff review |
| UI tests | Clear and issue-found Qt tests added | Pending CI |

## Known limitations

No improvement to the underlying collision model is claimed. Turning collision checks remain conservative AABB checks around a spherical tool envelope and only cover user-entered fixture boxes. They do not model machine kinematics, turret transforms, chuck/jaws, tailstock/subspindle, or continuous swept volumes.

## CI evidence

Pending final Linux tests, CodeQL, Windows startup probes, portable build, ZIP verification and packaged EXE smoke-test.
