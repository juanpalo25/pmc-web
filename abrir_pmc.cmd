@echo off
setlocal

rem Launcher de PMC Web. Doble clic abre la app en el navegador.
rem Usa el Python del .venv si existe; si no, el del sistema.

cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo.
echo === PMC Web ===
echo Abriendo la app en el navegador...
echo Dejá esta ventana abierta mientras usás la app.
echo Para cerrarla: cerrá el navegador y despues esta ventana con Ctrl+C.
echo.

"%PY%" -m streamlit run app\Inicio.py
if errorlevel 1 (
    echo.
    echo [ERROR] No se pudo abrir PMC. Si es la primera vez, corre instalar.cmd.
    pause
)

endlocal
