"""Normalización compartida entre la importación del catálogo y sus consultas."""

import re
import unicodedata


def normalizar_busqueda(texto: str) -> str:
    letras = unicodedata.normalize("NFKD", texto.casefold())
    sin_tildes = "".join(c for c in letras if not unicodedata.category(c).startswith("M"))
    return " ".join(re.findall(r"[^\W_]+", sin_tildes))
