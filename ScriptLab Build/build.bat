@echo off
setlocal EnableExtensions
title ScriptLab - EXE Builder

REM Immer im Ordner dieser BAT-Datei arbeiten.
cd /d "%~dp0"

set "SOURCE=ScriptLab_fixed.py"
set "APP_NAME=ScriptLab"
set "PY_CMD="

echo.
echo ========================================
echo        ScriptLab - EXE erstellen
echo ========================================
echo.

if not exist "%SOURCE%" (
    echo FEHLER: %SOURCE% wurde nicht gefunden.
    echo Lege build.bat und %SOURCE% in denselben Ordner.
    echo.
    pause
    exit /b 1
)

REM Python 3 ueber den Windows-Python-Launcher suchen.
where py >nul 2>nul
if not errorlevel 1 (
    py -3 --version >nul 2>nul
    if not errorlevel 1 set "PY_CMD=py -3"
)

REM Falls der Launcher nicht verfuegbar ist, "python" versuchen.
if not defined PY_CMD (
    where python >nul 2>nul
    if not errorlevel 1 set "PY_CMD=python"
)

if not defined PY_CMD (
    echo FEHLER: Python 3 wurde nicht gefunden.
    echo Installiere Python 3 und aktiviere waehrend der Installation
    echo die Option zum Hinzufuegen von Python zum PATH.
    echo.
    pause
    exit /b 1
)

echo Verwende:
%PY_CMD% --version
if errorlevel 1 goto :error

echo.
echo Pruefe pip...
%PY_CMD% -m pip --version >nul 2>nul
if errorlevel 1 (
    echo pip wird eingerichtet...
    %PY_CMD% -m ensurepip --upgrade
    if errorlevel 1 goto :error
)

echo.
echo Installiere bzw. aktualisiere PyInstaller...
%PY_CMD% -m pip install --upgrade pyinstaller
if errorlevel 1 goto :error

echo.
echo Erstelle %APP_NAME%.exe ...
%PY_CMD% -m PyInstaller --noconfirm --clean --onefile --windowed --name "%APP_NAME%" --distpath "%~dp0dist" --workpath "%~dp0build" --specpath "%~dp0build" "%~dp0%SOURCE%"
if errorlevel 1 goto :error

echo.
echo ========================================
echo BUILD ERFOLGREICH!
echo ========================================
echo EXE: "%~dp0dist\%APP_NAME%.exe"
echo.
echo Der Python-Quellcode wurde nicht geloescht oder veraendert.
echo Die EXE liegt im Unterordner dist.
echo.
pause
exit /b 0

:error
echo.
echo BUILD FEHLGESCHLAGEN. Pruefe die Fehlermeldung oben.
echo Der Quellcode wurde nicht geloescht.
echo.
pause
exit /b 1
