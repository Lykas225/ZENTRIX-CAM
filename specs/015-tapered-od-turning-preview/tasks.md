# Tasks — tapered OD turning preview

- [x] T001 Inspect OD roughing generator, operation records, UI, turning simulator and FANUC post restrictions.
- [x] T002 Specify endpoint-diameter, pass-depth, finish-allowance and NC-blocking requirements.
- [x] T003 Plan the generator, UI, persistence, simulation and test changes.
- [ ] T004 Add optional rear-face diameter and generate bounded diagonal roughing/finishing passes.
- [ ] T005 Add OD-only UI control, strategy visibility, capture and backward-compatible restore.
- [ ] T006 Validate the optional parameter in operation records and preserve it in project round-trips.
- [ ] T007 Add geometry, stepdown, finish, simulation, UI/persistence and NC-rejection regression tests.
- [ ] T008 Update README and CAM architecture documentation.
- [ ] T009 Run targeted tests, full Linux pytest, CodeQL and Windows portable CI.
- [ ] T010 Complete the evidence-based convergence review.

## Definition of Done

- Straight OD output is unchanged when endpoint diameters are equal.
- A taper is produced as connected multi-pass linear XZ cuts within the requested radial step.
- Optional finishing allowance and finishing feed apply at both endpoints.
- The turning simulation shows the taper.
- Older projects reopen as straight OD.
- Generic FANUC turning NC export rejects the unsupported diagonal path.
- Linux, CodeQL and Windows Portable CI pass.
