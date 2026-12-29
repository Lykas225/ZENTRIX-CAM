# Implementation review — portable user tool library

## Requirement review

| Requirement | Implementation | Evidence |
|---|---|---|
| Versioned .ztlib document | tool_library_io.py, schema version 1 | Pending CI |
| Milling tool records | Existing milling serializer/normalizer | Pending CI |
| Turning insert/holder records | Existing turning serializer/normalizer | Pending CI |
| Built-ins excluded | Export accepts only user custom dictionaries | Code review |
| ID/name conflict checks | Both categories checked against built-ins/current project and staged additions | Pending CI |
| Atomic import | Parsing returns both staged dictionaries; UI mutates only after success | UI tests pending CI |
| Atomic export | Temp file + os.replace | Unit test pending CI |
| File-menu integration | Export and import actions | UI tests pending CI |
| Existing operations preserved | Import does not edit operation records or tool IDs | Code review |

## Known limitations

The format contains tool geometry/limits and descriptive metadata only. It does not transfer stock, CAD models, operations, postprocessors, materials, machine configuration, cutting recipes or NC programs. User must save the .zcam project after importing records to persist them in that project.

## CI evidence

Pending final Linux tests, CodeQL, Windows startup probes, portable build, ZIP verification and packaged EXE smoke-test.
