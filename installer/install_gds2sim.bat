@echo off
setlocal EnableExtensions DisableDelayedExpansion
REM Installs or updates setupSim and gds2sim on Windows. Options: install_gds2sim.bat --help
REM This file only looks for Python. The steps are in install_gds2sim.py, taken from the folder of this file if it is
REM there, else downloaded.

set "PAGE=https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/installer/install_gds2sim.py"
set "STEPS=%~dp0install_gds2sim.py"

REM 3.13 and 3.14 first: openEMS for Windows has modules for these two
set "PYRUN="
for %%P in ("py -3.13" "py -3.14" "python3.13" "python3.14" "py -3" "python") do call :try %%~P
if not defined PYRUN goto nopython

if exist "%STEPS%" goto start
set "STEPS=%TEMP%\install_gds2sim_%RANDOM%.py"
curl.exe -fsSL -o "%STEPS%" "%PAGE%"
if errorlevel 1 goto nodownload

:start
%PYRUN% "%STEPS%" %*
set "CODE=%ERRORLEVEL%"
goto end

:nopython
echo ERROR: Python was not found. Install Python 3.13 from https://www.python.org/downloads/windows/
echo and choose "Add python.exe to PATH" there. Then start this file again.
set "CODE=1"
goto end

:nodownload
echo ERROR: %PAGE% could not be downloaded. Is there internet access?
set "CODE=1"
goto end

:end
REM started with a double click: keep the window open
if "%~1"=="" pause
exit /b %CODE%

:try
if defined PYRUN exit /b 0
%* -c "import sys; sys.exit(sys.version_info[0] != 3)" >nul 2>&1
if not errorlevel 1 set "PYRUN=%*"
exit /b 0
