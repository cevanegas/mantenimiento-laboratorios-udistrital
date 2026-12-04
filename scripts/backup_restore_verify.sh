#!/usr/bin/env bash
# Respaldo lógico y restauración en una base separada, con comparación fila a fila.
# Basado en el procedimiento del taller LibreReserva (sesión 14).
set -Eeuo pipefail
cd "$(dirname "$0")/.."

ENV_FILE=deploy/.env
SCALE=(-f deploy/docker-compose.yml -f deploy/docker-compose.scale.yml)
dc() { docker compose --env-file "$ENV_FILE" "${SCALE[@]}" "$@"; }
pg() { docker exec -i mant-postgres sh -c "$1"; }

mkdir -p dist
evidencia="$(mktemp -d "$PWD/dist/respaldo-XXXXXX")"
destino="mantenimiento_restaurada_$(date -u +%Y%m%d%H%M%S)"
consulta='SELECT id, orden_id, equipo_id, estado, fecha_hora FROM bitacora_ordenes ORDER BY id'
apis=$(docker ps --format '{{.Names}}' | grep -E '^mant-api-[ab]$' | sed 's/mant-api-/api_/' | tr '\n' ' ')

echo "Carpeta de evidencia: $evidencia"
(
  trap 'dc start $apis >/dev/null 2>&1 || true' EXIT
  dc stop $apis
  pg "psql -X -v ON_ERROR_STOP=1 -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" --csv -c \"$consulta\"" > "$evidencia/origen.csv"
  pg 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$evidencia/mantenimiento.dump"
  pg "createdb -U \"\$POSTGRES_USER\" -T template0 $destino"
  inicio=$(date +%s.%N)
  docker exec -i mant-postgres sh -c "pg_restore -U \"\$POSTGRES_USER\" --exit-on-error --single-transaction --no-owner -d $destino" < "$evidencia/mantenimiento.dump"
  fin=$(date +%s.%N); awk -v a="$inicio" -v b="$fin" 'BEGIN{printf "Duración de pg_restore: %.2f s\n", b-a}'
  pg "psql -X -v ON_ERROR_STOP=1 -U \"\$POSTGRES_USER\" -d $destino --csv -c \"$consulta\"" > "$evidencia/restaurada.csv"
  diff -u "$evidencia/origen.csv" "$evidencia/restaurada.csv"
  echo "Verificación exitosa: $(($(wc -l < "$evidencia/origen.csv") - 1)) filas idénticas en $destino."
)
