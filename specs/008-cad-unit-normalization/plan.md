# Plan: CAD Unit Normalization

1. Confirm Open CASCADE's STEP/IGES output unit behavior with generated inch-source fixtures. Check: imported mesh extents are expressed in millimeters.
2. Centralize format-aware scaling in cad_import.py. Check: native unit-aware formats always return 1.0 additional scale; STL alone accepts manual mm/inch scaling.
3. Apply the same helper to part import, obstacle import, and saved obstacle restoration. Check: legacy inch multipliers are discarded only for STEP/IGES/Inventor.
4. Clarify the unit selector and document the behavior. Check: UI text says manual scaling applies only to STL.
5. Run targeted CAD import tests, the full pytest suite, CodeQL and Windows portable CI. Check: all gates pass before marking the feature converged.
