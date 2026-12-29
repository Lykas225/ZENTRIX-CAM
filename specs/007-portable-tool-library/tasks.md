# Tasks — portable user tool library

- [x] T001 Specify .ztlib format, supported categories, conflict rules and atomic import behavior.
- [x] T002 Add versioned UTF-8 JSON serialization and strict envelope/record validation.
- [x] T003 Reuse existing milling and turning tool serializers and geometry validators.
- [x] T004 Reject built-in/existing ID and case-insensitive name conflicts for both families.
- [x] T005 Add atomic file writing, file-size cap and total tool-count cap.
- [x] T006 Add File-menu export/import actions and all-or-nothing UI integration.
- [x] T007 Add round-trip, malformed-input, conflict, atomicity and UI integration tests.
- [x] T008 Update README and CAM architecture documentation.
- [x] T009 Run Linux tests, CodeQL, Windows GUI startup probes, Portable ZIP verification and EXE smoke-test on final main commit.
- [x] T010 Verify both custom tool families and their operation references survive .zcam save/open.
- [x] T011 Rerun Linux tests, CodeQL, Windows GUI startup probes, Portable ZIP verification and EXE smoke-test after the .zcam persistence regression test. Linux run 52490965238: 780 passed; CodeQL run 52490965232: success; Windows Portable run 52490965235: success on cb029ca.
