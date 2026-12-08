"""Transforma el extracto oficial cities1000 y sus tablas auxiliares en CSV comprimido.

Uso: PYTHONPATH=apps/api python scripts/preparar_lugares_mapa.py CARPETA_DE_DESCARGA DESTINO.csv.gz
"""
import argparse
import csv
import gzip
import io
from pathlib import Path
from zipfile import ZipFile


from viajes.modules.nucleo.application.lugares_mapa import normalizar_busqueda


def preparar(origen: Path, destino: Path) -> None:
    paises = {campos[0]: campos[4] for texto in (origen / "countryInfo.txt").read_text().splitlines()
              if texto and not texto.startswith("#") and len(campos := texto.split("\t")) > 4}
    regiones = {c[0]: c[1] for texto in (origen / "admin1CodesASCII.txt").read_text().splitlines()
                if len(c := texto.split("\t")) > 1}
    cuenta = 0
    territorios = set()
    with ZipFile(origen / "cities1000.zip") as zip_ciudades, zip_ciudades.open("cities1000.txt") as datos:
        with destino.open("wb") as archivo, gzip.GzipFile(fileobj=archivo, filename="", mode="wb", mtime=0) as comprimido:
            with io.TextIOWrapper(comprimido, encoding="utf-8", newline="") as salida:
                escribir = csv.writer(salida, lineterminator="\n").writerow
                for fila in csv.reader(io.TextIOWrapper(datos, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
                    id, nombre, nombre_ascii, alias, lat, lon, clase, _, pais = fila[:9]
                    if clase != "P" or pais not in paises:
                        continue
                    region = regiones.get(f"{pais}.{fila[10]}", "")
                    alternativos = [a for a in alias.split(",") if 3 <= len(a) <= 80 and not a.isdecimal()][:20]
                    palabras = dict.fromkeys(normalizar_busqueda(" ".join([nombre, nombre_ascii, region, paises[pais], *alternativos])).split())
                    escribir([id, nombre, pais, region, lat, lon, fila[14] or 0, normalizar_busqueda(nombre), " ".join(palabras)])
                    cuenta += 1
                    territorios.add(pais)
    print(f"{cuenta} lugares; {len(territorios)} códigos de país o territorio")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origen", type=Path)
    parser.add_argument("destino", type=Path)
    args = parser.parse_args()
    preparar(args.origen, args.destino)
