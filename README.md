# Ruta en grupo

Aplicación web para organizar viajes entre varias personas. Reúne itinerario, tareas, votaciones, gastos compartidos y mapa con ubicación en tiempo real.

Proyecto académico de **Arquitectura de Aplicaciones Web**, Universidad Torcuato Di Tella. Desarrollado en equipo por **Facundo Amaya y Nicolás Palazón**. Docente: **Martín Urtasun**.

## Qué muestra

- Buscá una ciudad inicial, guardala para el viaje y usala para centrar el mapa.
- Compartí ubicación con el grupo en tiempo real. La web obtiene un permiso de sesión de un solo uso para conectarse al WebSocket de ubicaciones.
- Organizá actividades y tareas, votá propuestas y registrá pagos y gastos compartidos.

## Cómo está hecha

Next.js, React y TypeScript para la web; FastAPI y Python para la API; PostgreSQL con migraciones Alembic. Next reenvía las consultas HTTP a FastAPI por el mismo origen. El WebSocket se conecta directamente a la API. El backend es un **monolito modular**: los módulos separan dominio, aplicación y adaptadores, sin prometer que ya sean servicios independientes.

```mermaid
flowchart LR
  U[Navegador] --> W[Next.js]
  W -->|HTTP| A[FastAPI]
  U -->|WebSocket de ubicación| A
  A --> P[(PostgreSQL)]
```

Ejemplos de aportes de Nicolás, dentro del trabajo del equipo: el permiso de sesión de un solo uso para conectar el mapa, el flujo completo de búsqueda y guardado de la ciudad inicial, y la prueba de integración de ese recorrido. El [código del mapa](apps/web/src/features/mapa), la [implementación del WebSocket](apps/api/viajes/modules/tiempo_real/interface/ws.py) y la [prueba de la ciudad inicial](apps/api/tests/e2e/test_lugar_inicial_mapa.py) permiten seguir esas decisiones.

## Ejecutar en local

Requiere Docker con contenedores Linux y Docker Compose posterior a 2.33.1. La primera compilación descarga imágenes y dependencias. El mapa usa teselas externas; la búsqueda de ciudades usa el catálogo importado en PostgreSQL.

```sh
docker compose -f compose.dev.yaml up --build
```

Web: http://localhost:3000. OpenAPI: http://localhost:8000/api/docs. El servicio `seed` carga un viaje ficticio. Cuenta de demo local: `ana@demo.com` / `demo1234`. La web y la API se exponen solo en localhost; las credenciales de ejemplo no sirven para producción. Podés elegir otros puertos con `WEB_PORT` y `API_PORT`.

```sh
docker compose -f compose.dev.yaml exec -T api python -m pytest tests/unit -q
docker compose -f compose.dev.yaml exec -T web pnpm typecheck
bash scripts/smoke_compose.sh  # requiere curl en el host y la app levantada
docker compose -f compose.dev.yaml down
```

Datos de búsqueda geográfica: [GeoNames y atribución CC BY 4.0](apps/api/migrations/datos/GEONAMES.md).

Esta versión de portfolio incluye el código y la configuración de la demo local. La atribución de los datos geográficos se detalla arriba.
