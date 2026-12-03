#!/usr/bin/env bash
set -euo pipefail

mkdir -p dist/escalamiento

echo "=== Ejecución 1 y 2: 1 réplica (api_a) ==="
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
sleep 3
docker exec -i mant-postgres psql -U curso -d mantenimiento < migrations/002_seed.sql
python3 loadtest/prueba_escala.py --workers 10 --duration 30 | tee dist/escalamiento/run1_1rep_baja.json
docker stats --no-stream mant-api-a mant-postgres | tee dist/escalamiento/run1_stats.txt

docker exec -i mant-postgres psql -U curso -d mantenimiento < migrations/002_seed.sql
python3 loadtest/prueba_escala.py --workers 30 --duration 30 | tee dist/escalamiento/run2_1rep_alta.json
docker stats --no-stream mant-api-a mant-postgres | tee dist/escalamiento/run2_stats.txt

echo "=== Ejecución 3 y 4: 2 réplicas (api_a + api_b) ==="
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.scale.yml --env-file deploy/.env up -d --build
sleep 3
docker exec -i mant-postgres psql -U curso -d mantenimiento < migrations/002_seed.sql
python3 loadtest/prueba_escala.py --workers 10 --duration 30 | tee dist/escalamiento/run3_2rep_baja.json
docker stats --no-stream mant-api-a mant-api-b mant-postgres | tee dist/escalamiento/run3_stats.txt

docker exec -i mant-postgres psql -U curso -d mantenimiento < migrations/002_seed.sql
python3 loadtest/prueba_escala.py --workers 30 --duration 30 | tee dist/escalamiento/run4_2rep_alta.json
docker stats --no-stream mant-api-a mant-api-b mant-postgres | tee dist/escalamiento/run4_stats.txt

echo "=== Verificación de distribución de carga entre réplicas ==="
echo "Logs api_a: $(docker logs mant-api-a 2>&1 | wc -l)"
echo "Logs api_b: $(docker logs mant-api-b 2>&1 | wc -l)"
