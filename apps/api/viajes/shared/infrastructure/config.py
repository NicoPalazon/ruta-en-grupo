"""Configuración por variables de entorno (12-factor). Los secretos nunca van en el código."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

# Valores de firma que están (o estuvieron) escritos en el repo: sirven solo para desarrollo.
# En producción se rechazan aunque tengan el largo suficiente (REP-06).
_SECRETOS_VERSIONADOS = {
    "dev-secret-cambiar-en-produccion-32b",
    "solo-desarrollo-local-arqweb-no-produccion",
    "cambiar-en-produccion-por-un-secreto-largo",
}
_MINIMO_BYTES_SECRETO = 32


@dataclass(frozen=True)
class Config:
    database_url: str
    jwt_secret: str
    max_miembros_por_viaje: int
    cors_origenes: list[str]
    migrar_al_iniciar: bool
    cookie_segura: bool  # cookie de sesión solo por HTTPS (producción)
    url_web: str  # dirección de la web, para armar enlaces en los correos (API-06)
    correo_dir: str | None  # si está definido, los correos se escriben ahí (tests); si no, al log


def leer_config(env: Mapping[str, str]) -> Config:
    prod = env.get("ENTORNO") == "produccion"
    secreto = env.get("JWT_SECRET") or ("" if prod else "dev-secret-cambiar-en-produccion-32b")
    if prod:
        # REP-06: en producción la clave tiene que venir de afuera, ser larga y no ser una de las del repo.
        if not secreto:
            raise RuntimeError("JWT_SECRET es obligatorio en producción")
        if len(secreto.encode()) < _MINIMO_BYTES_SECRETO:
            raise RuntimeError(f"JWT_SECRET debe tener al menos {_MINIMO_BYTES_SECRETO} bytes en producción")
        if secreto in _SECRETOS_VERSIONADOS:
            raise RuntimeError("JWT_SECRET usa un valor de desarrollo que está en el repositorio")
        if env.get("COOKIE_SEGURA", "true") != "true":
            raise RuntimeError("COOKIE_SEGURA es obligatoria en producción")
    url = env.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/viajes")
    # SQLAlchemy async necesita el driver asyncpg.
    url = url.replace("postgres://", "postgresql://", 1).replace("postgresql://", "postgresql+asyncpg://", 1)
    origenes = [o.strip().rstrip("/") for o in env.get("CORS_ORIGENES", "http://localhost:3000").split(",") if o.strip()]
    if prod and env.get("CORS_ORIGENES") and any(not origen.startswith("https://") for origen in origenes):
        raise RuntimeError("CORS_ORIGENES debe usar HTTPS en producción")
    return Config(
        database_url=url,
        jwt_secret=secreto,
        max_miembros_por_viaje=int(env.get("MAX_MIEMBROS_POR_VIAJE", "20")),
        cors_origenes=origenes,
        migrar_al_iniciar=env.get("MIGRAR_AL_INICIAR", "true") == "true",
        cookie_segura=env.get("COOKIE_SEGURA", "true" if prod else "false") == "true",
        url_web=env.get("URL_WEB") or (origenes[0] if origenes else "http://localhost:3000"),
        correo_dir=env.get("CORREO_DIR") or ("/var/spool/viajes/correos" if prod else None),
    )


@lru_cache
def config() -> Config:
    return leer_config(os.environ)
