@echo off
setlocal enabledelayedexpansion

rem ============================================================================
rem PMC Web - Instalador para Windows
rem
rem Hace:
rem   1. Chequea Python 3.11+ y Node 20+ (instala con winget si falta).
rem   2. Crea .venv e instala las dependencias de Python.
rem   3. Pide la ruta de OneDrive/PMC y escribe el .env.
rem   4. Aplica migraciones a la base.
rem   5. Si hay archivos en PMC/Entrada, reconstruye la base (ingest).
rem   6. Crea acceso directo "PMC" en el escritorio.
rem ============================================================================

cd /d "%~dp0"

echo.
echo ============================================================================
echo    PMC Web - Instalador
echo ============================================================================
echo.

rem --- 1. Python ---------------------------------------------------------------

echo [1/6] Verificando Python...
where python >nul 2>nul
if errorlevel 1 (
    echo    Python no encontrado. Intentando instalar con winget...
    where winget >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] winget no esta disponible. Instala Python 3.12 desde:
        echo         https://www.python.org/downloads/
        echo         Marca "Add Python to PATH" durante la instalacion.
        echo         Volve a ejecutar este script despues.
        pause
        exit /b 1
    )
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo [ERROR] No se pudo instalar Python con winget.
        pause
        exit /b 1
    )
    echo    Python instalado. Cerra y abri una nueva consola, y volve a ejecutar este script
    echo    para que tome el PATH actualizado.
    pause
    exit /b 0
)
for /f "tokens=*" %%v in ('python --version') do echo    %%v OK

rem --- 2. Node -----------------------------------------------------------------

echo.
echo [2/6] Verificando Node.js...
where node >nul 2>nul
if errorlevel 1 (
    echo    Node no encontrado. Intentando instalar con winget...
    where winget >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] winget no esta disponible. Instala Node 20 LTS desde:
        echo         https://nodejs.org/
        pause
        exit /b 1
    )
    winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo [ERROR] No se pudo instalar Node.
        pause
        exit /b 1
    )
    echo    Node instalado. Cerra y abri una nueva consola, y volve a ejecutar.
    pause
    exit /b 0
)
for /f "tokens=*" %%v in ('node --version') do echo    Node %%v OK

rem --- 3. Entorno virtual + deps ----------------------------------------------

echo.
echo [3/6] Creando entorno virtual e instalando dependencias...
if not exist ".venv" (
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] No se pudo crear .venv.
        pause
        exit /b 1
    )
)
.venv\Scripts\python.exe -m pip install --quiet --upgrade pip --trusted-host pypi.org --trusted-host files.pythonhosted.org
.venv\Scripts\python.exe -m pip install --quiet --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Fallo la instalacion de dependencias Python.
    pause
    exit /b 1
)
echo    Dependencias OK

rem --- 4. .env -----------------------------------------------------------------

echo.
echo [4/6] Configurando .env...
if exist ".env" (
    echo    .env ya existe, lo dejo como esta. Si queres cambiarlo, editalo a mano.
) else (
    echo.
    echo    Ingresa la ruta local de la carpeta PMC sincronizada.
    echo    Ejemplo: C:\Users\%USERNAME%\OneDrive\PMC
    echo.
    set /p "ONEDRIVE_PATH=    Ruta PMC: "
    if "!ONEDRIVE_PATH!"=="" (
        echo [ERROR] Ruta vacia. Volve a ejecutar y escribi la ruta.
        pause
        exit /b 1
    )
    > .env echo # Ruta local a la carpeta PMC.
    >> .env echo ONEDRIVE_PMC=!ONEDRIVE_PATH!
    >> .env echo.
    >> .env echo DB_PATH=data\pmc.sqlite
    >> .env echo.
    >> .env echo NODE_BIN=
    echo    .env creado apuntando a: !ONEDRIVE_PATH!

    rem Crear subcarpetas si no existen
    if not exist "!ONEDRIVE_PATH!\Entrada" mkdir "!ONEDRIVE_PATH!\Entrada" 2>nul
    if not exist "!ONEDRIVE_PATH!\Config\cambios" mkdir "!ONEDRIVE_PATH!\Config\cambios" 2>nul
    echo    Subcarpetas Entrada/ y Config/cambios/ aseguradas.
)

rem --- 5. Migraciones + rebuild opcional --------------------------------------

echo.
echo [5/6] Aplicando migraciones de la base...
.venv\Scripts\python.exe -m pmc.db
if errorlevel 1 (
    echo [ERROR] Fallo la migracion de la base.
    pause
    exit /b 1
)

rem Si hay archivos en PMC/Entrada, ofrecemos rebuild.
for /f "usebackq delims=" %%L in (`.venv\Scripts\python.exe -c "from pmc.config import settings; print(settings.entrada or '')"`) do set "ENTRADA=%%L"

if defined ENTRADA if exist "!ENTRADA!" (
    dir /b "!ENTRADA!\*.xls*" >nul 2>nul
    if not errorlevel 1 (
        echo.
        echo    Encontre archivos en !ENTRADA!.
        set /p "DO_REBUILD=    Queres reconstruir la base desde esos archivos ahora? (s/N): "
        if /i "!DO_REBUILD!"=="s" (
            .venv\Scripts\python.exe -m pmc.ingest.rebuild
        )
    )
)

rem --- 6. Shortcut en el escritorio -------------------------------------------

echo.
echo [6/6] Creando acceso directo "PMC" en el escritorio...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\crear_shortcut.ps1"
if errorlevel 1 (
    echo    [WARN] No se pudo crear el acceso directo. Podes abrir la app con abrir_pmc.cmd.
)

echo.
echo ============================================================================
echo  INSTALACION COMPLETA
echo ============================================================================
echo.
echo  Abri "PMC" desde el escritorio para arrancar la app.
echo  Guia de uso: docs\guia_uso_app.pdf
echo.
pause

endlocal
