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

## Fases

0. Esqueleto + migración desde el kit actual (**en curso**).
1. Paridad base: `armar_entrada.py` desde SQLite + `run_engine.js` → mismos resultados que el libro.
2. Ingestor de exportes de OneDrive.
3. App Streamlit local.
4. Instalador para el jefe.
5. Mejoras del motor (§4b).

Ver [`CHANGELOG.md`](CHANGELOG.md) para qué cambió en cada versión.
