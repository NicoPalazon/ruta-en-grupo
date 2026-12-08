"""Contadores por proceso y resumen de latencias, sin etiquetas de usuario o viaje."""

from collections import Counter, defaultdict, deque
from math import ceil

contadores: Counter[str] = Counter()
muestras_por_nombre: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=4096))


def medir(nombre: str, segundos: float) -> None:
    registrar_muestra(nombre, max(0, segundos) * 1000)


def registrar_muestra(nombre: str, valor: float) -> None:
    muestras_por_nombre[nombre].append(valor)


def resumen() -> dict:
    salida = dict(contadores)
    for nombre, muestras in muestras_por_nombre.items():
        valores = sorted(muestras)
        salida[nombre] = {"muestras": len(valores), "p95": round(valores[ceil(len(valores) * 0.95) - 1], 2)}
    return salida
