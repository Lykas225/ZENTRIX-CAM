# Plan: Limited FANUC Turning NC Backplot

1. Add a dedicated parser for ZENTRIX two-axis turning G00/G01 output, with strict modal and address validation. Check: generated output parses; unknown modes/cycles fail closed.
2. Map diameter-mode X to radial X/2, keep Y on spindle centerline and retain G54-relative Z. Check: parser output matches the source turning preview dimensions.
3. Dispatch by explicit turning header while preserving the existing milling parser. Check: both dialects parse from the same file-loading action.
4. Translate by the selected WCS and show a turning-specific status label. Check: Qt test verifies overlay coordinates and text.
5. Document unsupported turning canned cycles and run full Linux, CodeQL and Windows portable CI. Check: build and EXE smoke-test pass.
