# Datos de GeoNames para el mapa

Datos de [GeoNames](https://www.geonames.org/), con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). La versión de la migración 0019 usa una copia obtenida el 20-11-2026. Se seleccionaron las localidades del extracto cities1000 con código de país válido y se añadieron región y texto para buscar. Las coordenadas están en WGS84. La búsqueda de la aplicación no envía el texto a GeoNames.

| Archivo de [descarga oficial](https://download.geonames.org/export/dump/readme.txt) | SHA-256 |
|---|---|
| cities1000.zip | `0770230481be281550b5dbea5da5bb1d090e56320eceef3643ea047f7cadf62f` |
| admin1CodesASCII.txt | `2e4867f5397acb056ea26377601b57af37cb4c81399770225018e9e439e91ad3` |
| countryInfo.txt | `79f8f59ea01cbb40438bf1856dd6c2ff201f03f8fc72d0530b2646aaf603ef04` |
| CSV derivado en este directorio | `9cec58348621371b667a1a2b3564a162dce517681e363c8f646f2a2f7156bae3` |

Para preparar un nuevo extracto, descargar los tres archivos en el mismo directorio y ejecutar `PYTHONPATH=apps/api python scripts/preparar_lugares_mapa.py CARPETA_ORIGEN DESTINO.csv.gz`. Conservar el archivo de 0019 para reproducir esa migración. El extracto inicial contiene 172.046 localidades en 246 códigos de país o territorio.
