#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8080}"

echo "=== 0. Reiniciando BD con 3 equipos disponibles ==="
docker exec -i mant-postgres psql -U curso -d mantenimiento < migrations/002_seed.sql

echo "=== 1. 08:00 - Docente reporta falla en Equipo 1 ==="
ORDEN_ID=$(curl -sf -X POST "$BASE_URL/api/v1/ordenes"   -H "Content-Type: application/json"   -d '{"equipo_id":1,"tipo_falla":"No enciende","prioridad":"alta","responsable":"docente_1","fecha_hora":"2026-12-02T08:00:00"}'   | jq -r '.id')
echo "Orden creada: $ORDEN_ID"

echo "=== 2. 08:15 - Coordinación asigna técnico ==="
curl -sf -X PATCH "$BASE_URL/api/v1/ordenes/$ORDEN_ID/asignar"   -H "Content-Type: application/json"   -d '{"tecnico":"tecnico_1","responsable":"coord_1","fecha_hora":"2026-12-02T08:15:00"}' | jq

echo "=== 3. 09:00 - Técnico inicia reparación ==="
curl -sf -X PATCH "$BASE_URL/api/v1/ordenes/$ORDEN_ID/iniciar"   -H "Content-Type: application/json"   -d '{"responsable":"tecnico_1","fecha_hora":"2026-12-02T09:00:00"}' | jq

echo "=== 4. 09:30 - Consulta coordinación (Esperado: 2 disponibles, 1 en reparación) ==="
curl -sf "$BASE_URL/api/v1/laboratorios/Lab-Redes-1/disponibilidad?fecha_hora=2026-12-02T09:30:00" | jq '.resumen'

echo "=== 5. 10:30 - Técnico cierra orden (Esperado: 90 min reparación, 150 min fuera de servicio) ==="
curl -sf -X PATCH "$BASE_URL/api/v1/ordenes/$ORDEN_ID/cerrar"   -H "Content-Type: application/json"   -d '{"responsable":"tecnico_1","trabajo_realizado":"Cambio de fuente","fecha_hora":"2026-12-02T10:30:00"}' | jq

echo "=== 6. Repetición de cierre (Esperado: procesado=false) ==="
curl -sf -X PATCH "$BASE_URL/api/v1/ordenes/$ORDEN_ID/cerrar"   -H "Content-Type: application/json"   -d '{"responsable":"tecnico_1","trabajo_realizado":"Cambio de fuente","fecha_hora":"2026-12-02T10:30:00"}' | jq

echo "=== 7. Consulta final (Esperado: 3 disponibles, MTTR=90) ==="
curl -sf "$BASE_URL/api/v1/laboratorios/Lab-Redes-1/disponibilidad" | jq '.resumen'

echo "=== 8. Verificación en PostgreSQL (Esperado: cierres = 1) ==="
docker exec mant-postgres psql -U curso -d mantenimiento -c   "SELECT COUNT(*) AS cierres FROM bitacora_ordenes WHERE orden_id = $ORDEN_ID AND estado = 'cerrada';"
