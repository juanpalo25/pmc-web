# PMC Web — Plan Mensual de Compras

Reemplazo del kit en Excel del jefe por una app local en Windows con base SQLite, ingestor de los exportes del sistema y el motor del kit (`Calculo_PMC.js`) corriendo en Node.

Ver [`CLAUDE.md`](CLAUDE.md) para el contexto completo (fuentes, lógica del motor, fases).

## Requisitos
- Windows 10/11
- Python 3.12+
- Node.js 20+ LTS
- OneDrive con la carpeta `PMC/` sincronizada
- Git (para `git pull` al actualizar)

No requiere Excel ni PostgreSQL.

## Instalación (manual, mientras no exista `instalar.cmd`)

```powershell
git clone <url-privada> pmc-web
cd pmc-web
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd pmc\engine
npm install
cd ..\..
copy .env.example .env
# editar .env: ONEDRIVE_PMC apuntando a la carpeta sincronizada
```

## Migración inicial (Fase 0)

Carga los parámetros, la semilla de OC, el forecast de dic-26 y el histórico de ventas desde el kit actual del jefe (que vive localmente en `referencia/kit/`, fuera de git):

```powershell
python -m migracion.importar_modelo_actual `
    --modelo referencia\kit\Modelo_PMC.xlsx `
    --historico referencia\kit\Historico_PMC.csv
```

Al terminar, `data/pmc.sqlite` tiene toda la configuración lista para la Fase 1 (paridad).

## Estructura del repo

Ver [`CLAUDE.md`](CLAUDE.md) §6.

## Cómo usar

### Correr el ingestor (línea de comandos)

```powershell
python -m pmc.ingest                         # procesa PMC/Entrada y PMC/Config/cambios
python -m pmc.pipeline.correr_pmc            # corre el motor
python -m scripts.paridad --libro referencia\kit\Modelo_PMC.xlsx    # valida paridad
```

### Abrir la app Streamlit

```powershell
streamlit run app\Inicio.py
```

Se abre en `http://localhost:8501`. Las pantallas de la izquierda (Cargas, Calidad…)
reemplazan la edición manual del `Modelo_PMC.xlsx`.

## Fases

0. ✅ Esqueleto + migración desde el kit actual.
1. ✅ Paridad base: `armar_entrada.py` desde SQLite → 12/12 bloques idénticos al libro.
2. ✅ Ingestor de exportes + eventos de configuración compartidos entre equipos.
3. ✅ App Streamlit local: Cargas, Calidad, Parámetros, Historial, Corridas,
   Resultados, Escenarios, Familias FMG, Export a Excel.
4. ✅ Instalador: `instalar.cmd`, `actualizar.cmd`, `abrir_pmc.cmd`, shortcut en Desktop.
5. Mejoras del motor (§4b de CLAUDE.md).

Ver [`CHANGELOG.md`](CHANGELOG.md) para qué cambió en cada versión.
