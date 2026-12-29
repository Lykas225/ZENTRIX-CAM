# Implementation review — portable user tool library

**Review date:** 2026-12-29  
**Implementation commit:** `03cc17b87f39377a90175bb027669f870c228e84`  
**Status:** Converged; Linux, CodeQL and Windows portable CI passed.

## Requirement review

| Requirement | Implementation | Evidence |
|---|---|---|
| Versioned .ztlib document | `tool_library_io.py`, schema version 1 | Passed; round-trip and envelope tests in Linux run 52490043432. |
| Milling tool records | Existing milling serializer/normalizer | Passed; round-trip and validation tests in run 52490043432. |
| Turning insert/holder records | Existing turning serializer/normalizer | Passed; round-trip and validation tests in run 52490043432. |
| Built-ins excluded | Export accepts only user custom dictionaries | Passed; export tests and code review. |
| ID/name conflict checks | Both categories checked against built-ins/current project and staged additions | Passed; ID and case-insensitive name conflict tests in run 52490043432. |
| Atomic import | Parsing returns both staged dictionaries; UI mutates only after success | Passed; mixed-library rejection and UI integration tests in run 52490043432. |
| Atomic export | Temp file + `os.replace` | Passed; atomic replacement test in run 52490043432. |
| File-menu integration | Export and import actions | Passed; UI integration tests in run 52490043432. |
| Existing operations preserved | Import does not edit operation records or tool IDs | Preserved by implementation scope and full regression suite. |
| Imported tools persist in .zcam | Save/open regression test covers milling and turning custom tools plus operation references in mill/lathe histories | Pending final CI rerun |

## Known limitations

The format contains tool geometry/limits and descriptive metadata only. It does not transfer stock, CAD models, operations, postprocessors, materials, machine configuration, cutting recipes or NC programs. User must save the .zcam project after importing records to persist them in that project.

The library format is versioned UTF-8 JSON with a 5 MB file-size limit and a 500-record combined limit. Built-in tool records are never exported or overwritten. Any validation or conflict error rejects the complete import before project state changes.

## CI evidence

- **Linux full suite:** run [52490043432](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043432) passed; **779 tests passed**.
- **CodeQL:** run [52490043485](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043485) passed.
- **Windows Portable:** run [52490043430](https://github.com/Lykas225/ZENTRIX-CAM/actions/runs/52490043430) passed CAM core tests, Qt/VTK startup checks, PyInstaller, portable ZIP verification and packaged EXE smoke-test.
- **Artifact:** `ZENTRIX_CAM_Windows11_Portable`, ID `18132385905`, 195,552,963 bytes; retained until 2027-01-28.

**Convergence:** The initial import/export implementation passed all software gates on commit `03cc17b`. A follow-up .zcam save/open regression test is now included; its final CI rerun is pending. This feature only imports/exports tool definitions; it does not enable NC output or certify any toolpath for production machining.
