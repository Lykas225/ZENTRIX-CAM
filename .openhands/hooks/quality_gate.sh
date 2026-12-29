#!/usr/bin/env bash
set -uo pipefail

cd "${OPENHANDS_PROJECT_DIR:-$PWD}"

export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
export PYVISTA_OFF_SCREEN=true
export MPLBACKEND=Agg

if ! python -m compileall -q zentrix_cam; then
  echo '{"decision":"deny","reason":"Python compilation failed. Fix syntax/import compilation errors before finishing."}'
  exit 2
fi

if ! python -m pytest -q; then
  echo '{"decision":"deny","reason":"ZENTRIX CAM tests failed. Fix the failing tests before finishing."}'
  exit 2
fi

exit 0
