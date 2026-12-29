# Implementation plan — separate remaining-stock mesh after OD parting

## Design

1. Pre-validate every `turning_parting` record before allocating the axial grid.
2. Merge overlapping or touching axial cutoff bands so duplicate cuts do not create contradictory mesh intervals.
3. Add each exact band boundary and the adjacent floating-point samples using `numpy.nextafter`.
4. Keep the union of cutoff bands as a boolean axial mask. Set outer and inner radii to zero only within the exact mask.
5. Exclude gap samples from remaining-wall checks and volume integration naturally through zero cross-section.
6. Split non-gap axial indices into contiguous intervals and create a separate `pyvista.StructuredGrid` surface mesh for each interval.
7. Combine component meshes without merging their points, preserving disconnected topology.
8. Return band positions and component count, and surface those facts in the lathe status UI.
9. Add tests for one gap, multiple gaps, exact boundaries, connectivity labels and the sample budget.
10. Retain the explicit limitations: mesh components are not B-rep solids and no workholding simulation is implied.

## Modules

- `zentrix_cam/turning_simulation.py`
- `zentrix_cam/main.py`
- `tests/test_turning_simulation.py`
- `README_RU.md`
- `docs/CAM_ARCHITECTURE.md`

## Verification

Run the full Linux test suite, CodeQL Python/Actions, Windows CAM core tests, GUI startup probes, PyInstaller portable build, ZIP verification and packaged EXE smoke test on the final main commit. No real-machine test is in scope.
