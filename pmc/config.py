"""Lectura de configuración desde .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    root: Path
    onedrive_pmc: Path | None
    db_path: Path
    node_bin: str

    @property
    def entrada(self) -> Path | None:
        """Carpeta inmutable con todos los archivos subidos (ningún equipo mueve nada)."""
        return (self.onedrive_pmc / "Entrada") if self.onedrive_pmc else None

    @property
    def config_dir(self) -> Path | None:
        return (self.onedrive_pmc / "Config") if self.onedrive_pmc else None

    @property
    def cambios(self) -> Path | None:
        """Eventos append-only de parámetros y listas compartidos entre equipos."""
        return (self.onedrive_pmc / "Config" / "cambios") if self.onedrive_pmc else None


def _as_path(value: str | None) -> Path | None:
    if not value:
        return None
    return Path(os.path.expandvars(value)).expanduser()


def load_settings() -> Settings:
    db_rel = os.getenv("DB_PATH", "data/pmc.sqlite")
    db_path = ROOT / db_rel if not Path(db_rel).is_absolute() else Path(db_rel)
    return Settings(
        root=ROOT,
        onedrive_pmc=_as_path(os.getenv("ONEDRIVE_PMC")),
        db_path=db_path,
        node_bin=os.getenv("NODE_BIN") or "node",
    )


settings = load_settings()
