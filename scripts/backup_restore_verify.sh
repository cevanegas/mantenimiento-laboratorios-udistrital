#!/usr/bin/env bash
set -euo pipefail

mkdir -p dist
evidencia_dir=$(mktemp -d "$PWD/dist/respaldo-XXXXXX")
base_destino="mantenimiento_restaurada_$(date +%H%M%S)"

echo "Carpeta de evidencia: $evidencia_dir"

docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.scale.yml --env-file deploy/.env stop api_a api_b || true

docker exec mant-postgres psql -X -U curso -d mantenimiento -At   -c 'SELECT id,orden_id,equipo_id,estado,fecha_hora FROM bitacora_ordenes ORDER BY id'   > "$evidencia_dir/esperadas.txt"

docker exec mant-postgres pg_dump -U curso -d mantenimiento -Fc   > "$evidencia_dir/mantenimiento.dump"   2> "$evidencia_dir/pg_dump.log"

docker exec mant-postgres createdb -U curso "$base_destino"

docker exec -i mant-postgres pg_restore -U curso -d "$base_destino"   --no-owner --no-privileges --exit-on-error   < "$evidencia_dir/mantenimiento.dump"

docker exec mant-postgres psql -X -U curso -d "$base_destino" -At   -c 'SELECT id,orden_id,equipo_id,estado,fecha_hora FROM bitacora_ordenes ORDER BY id'   > "$evidencia_dir/restauradas.txt"

diff -u "$evidencia_dir/esperadas.txt" "$evidencia_dir/restauradas.txt"
echo "Verificación exitosa: diff terminó con código 0 (filas idénticas)."

docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.scale.yml --env-file deploy/.env start api_a api_b || true
