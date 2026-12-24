@echo off
cd /d "%~dp0"
pyinstaller --noconfirm --clean --windowed --name ZENTRIX_CAM ^
  --collect-all pyvista --collect-all pyvistaqt --collect-all vtk ^
  --collect-all OCP zentrix_cam\main.py
echo.
echo Build result is in dist\ZENTRIX_CAM\
pause
