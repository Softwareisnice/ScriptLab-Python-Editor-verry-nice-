@echo off
setlocal EnableExtensions
title ScriptLab - EXE Builder

REM
cd /d "%~dp0"

set "SOURCE=ScriptLab_fixed.py"
set "APP_NAME=ScriptLab"
set "PY_CMD="

echo.
echo ========================================
echo       Create ScriptLab - EXE 
echo ========================================
echo.

if not exist "%SOURCE%" (
    echo FEHLER: %SOURCE% wurde nicht gefunden.
    echo Put build.bat and %SOURCE% in the same Directory.
    echo.
    pause
    exit /b 1
)

REM search Python 3 from Lancher...
where py >nul 2>nul
if not errorlevel 1 (
    py -3 --version >nul 2>nul
    if not errorlevel 1 set "PY_CMD=py -3"
)

REM search "python"...
if not defined PY_CMD (
    where python >nul 2>nul
    if not errorlevel 1 set "PY_CMD=python"
)

if not defined PY_CMD (
    echo FEHLER: Python 3 not fund
    echo Install Python 3
    echo.
    pause
    exit /b 1
)

echo use:
%PY_CMD% --version
if errorlevel 1 goto :error

echo.
echo check pip...
%PY_CMD% -m pip --version >nul 2>nul
if errorlevel 1 (
    echo pip...
    %PY_CMD% -m ensurepip --upgrade
    if errorlevel 1 goto :error
)

echo.
echo Install/Update PyInstaller...
%PY_CMD% -m pip install --upgrade pyinstaller
if errorlevel 1 goto :error

echo.
echo create %APP_NAME%.exe...
%PY_CMD% -m PyInstaller --noconfirm --clean --onefile --windowed --name "%APP_NAME%" --distpath "%~dp0dist" --workpath "%~dp0build" --specpath "%~dp0build" "%~dp0%SOURCE%"
if errorlevel 1 goto :error

echo.
echo ========================================
echo BUILD SUCESFULL!
echo ========================================
echo EXE: "%~dp0dist\%APP_NAME%.exe"
echo.
echo EXE is in Directory dist.
echo.
pause
exit /b 0

:error
echo.
echo ERROR
echo.
pause
exit /b 1
