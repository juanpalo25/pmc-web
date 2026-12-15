@echo off
setlocal

rem Actualiza PMC Web: git pull + deps + migraciones.
rem Correr solo cuando Juan avisa que hay cambios.

cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo.
echo === Actualizando PMC Web ===
echo.

echo [1/4] Trayendo cambios de GitHub...
git pull
if errorlevel 1 (
    echo [ERROR] No se pudo traer los cambios. Chequea tu conexion o avisa a Juan.
    pause
    exit /b 1
)

echo.
echo [2/4] Actualizando dependencias de Python...
"%PY%" -m pip install --quiet --trusted-host pypi.org --trusted-host files.pythonhosted.org --upgrade -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Fallo la instalacion de dependencias.
    pause
    exit /b 1
)

echo.
echo [3/4] Aplicando migraciones de la base...
"%PY%" -m pmc.db
if errorlevel 1 (
    echo [ERROR] Fallo la migracion de la base.
    pause
    exit /b 1
)

echo.
echo [4/4] Listo.
echo.
echo PMC Web actualizado. Reinicia la app (cerra y abri "PMC" en el escritorio).
echo.
pause

endlocal
