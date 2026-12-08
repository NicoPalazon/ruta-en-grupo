#!/usr/bin/env bash
# Smoke test de punta a punta contra la app levantada con compose.dev.yaml.
# Ejecutar con la app y el servicio seed de esta copia local:
#   bash scripts/smoke_compose.sh
# Comprueba lo que un compañero haría al abrir la app: API sana, viaje de demo cargado
# y login desde la web (a través del rewrite de Next) con la cookie de sesión.
set -euo pipefail

API="http://localhost:${API_PORT:-8000}"
WEB="http://localhost:${WEB_PORT:-3000}"
COOKIES="$(mktemp)"
limpiar_sesion() {
  if grep -q $'\tsesion\t' "$COOKIES"; then
    curl -fsS -b "$COOKIES" -o /dev/null -X POST "$WEB/api/v1/auth/salir" || true
  fi
  rm -f "$COOKIES"
}
trap limpiar_sesion EXIT

echo "→ API sana"
curl -fsS "$API/health/ready"; echo

echo "→ Esperar a que termine el servicio seed (evitar carreras con su cuenta de demo)"
docker compose -f compose.dev.yaml wait seed

echo "→ La web responde (Next compila la página en el primer pedido)"
for i in $(seq 1 30); do
  if curl -fsS -o /dev/null "$WEB/ingresar"; then break; fi
  [ "$i" = 30 ] && { echo "La web no respondió"; exit 1; }
  sleep 2
done

echo "→ Login a través de Next: devuelve la cookie httpOnly 'sesion'"
curl -fsS -c "$COOKIES" -o /dev/null -X POST "$WEB/api/v1/auth/login" \
  -H 'content-type: application/json' -d '{"email":"ana@demo.com","password":"demo1234"}'
grep -q $'\tsesion\t' "$COOKIES" || { echo "No llegó la cookie de sesión"; exit 1; }
grep -q '^#HttpOnly_' "$COOKIES" || { echo "La cookie no es httpOnly"; exit 1; }

echo "→ Con la cookie, Mis viajes trae el viaje de demo"
curl -fsS -b "$COOKIES" "$WEB/api/v1/viajes" | grep -q '"cantidadMiembros"' || { echo "Mis viajes no devolvió el viaje"; exit 1; }

echo "→ Mis viajes se renderiza en el servidor: el HTML ya trae el viaje (WEB-02)"
curl -fsS -b "$COOKIES" "$WEB/" | grep -q 'Bariloche en verano' || { echo "El HTML de / no trae los viajes"; exit 1; }

echo "✓ Smoke test OK"
