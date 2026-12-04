#!/usr/bin/env bash
# Caso de la ficha (Grupo 4) ejecutado por HTTP contra la API desplegada.
# Esperado: 09:30 → 2 disponibles / 1 en reparación; cierre 10:30 → 90 min reparación y
# 150 min fuera de servicio; el cierre repetido no duplica la anotación (1 cierre en bitácora).
set -euo pipefail
cd "$(dirname "$0")/.."

BASE_URL="${BASE_URL:-http://127.0.0.1:8080}"
FECHA="${FECHA_FICHA:-2026-12-02}"
psql_db() { docker exec -i mant-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' sh "$@"; }
falla=0
verificar() { # verificar <descripcion> <esperado> <obtenido>
  if [[ "$2" == "$3" ]]; then echo "  OK    $1: $3"; else echo "  FALLA $1: esperado=$2 obtenido=$3"; falla=1; fi
}
post()  { curl -sS -f -X POST  "$BASE_URL$1" -H 'Content-Type: application/json' -d "$2"; }
patch() { curl -sS -f -X PATCH "$BASE_URL$1" -H 'Content-Type: application/json' -d "$2"; }

echo "Versión: $(git rev-parse --short HEAD 2>/dev/null || echo sin-git) · API: $BASE_URL"
echo "=== 0. Datos iniciales: 3 equipos disponibles ==="
psql_db -q -f /migrations/002_seed.sql >/dev/null
curl -sS -f "$BASE_URL/api/v1/laboratorios/Lab-Redes-1/disponibilidad" | jq -c '.resumen'

echo "=== 1. ${FECHA} 08:00 · Docente reporta falla en EQ-LAB1-01 ==="
R=$(post /api/v1/ordenes "{\"equipo_id\":1,\"tipo_falla\":\"No enciende\",\"prioridad\":\"alta\",\"responsable\":\"docente_1\",\"fecha_hora\":\"${FECHA}T08:00:00\"}")
echo "$R" | jq -c .
ORDEN_ID=$(echo "$R" | jq -r '.id')

echo "=== 2. 08:15 · Coordinación asigna técnico (misma orden $ORDEN_ID) ==="
patch "/api/v1/ordenes/$ORDEN_ID/asignar" "{\"tecnico\":\"tecnico_1\",\"responsable\":\"coord_1\",\"fecha_hora\":\"${FECHA}T08:15:00\"}" | jq -c .

echo "=== 2b. Asignación simultánea repetida (esperado HTTP 409) ==="
code=$(curl -sS -o /dev/null -w '%{http_code}' -X PATCH "$BASE_URL/api/v1/ordenes/$ORDEN_ID/asignar" \
  -H 'Content-Type: application/json' -d "{\"tecnico\":\"tecnico_2\",\"responsable\":\"coord_2\",\"fecha_hora\":\"${FECHA}T08:15:00\"}")
verificar "segunda asignación" 409 "$code"

echo "=== 3. 09:00 · Técnico inicia la reparación ==="
patch "/api/v1/ordenes/$ORDEN_ID/iniciar" "{\"responsable\":\"tecnico_1\",\"fecha_hora\":\"${FECHA}T09:00:00\"}" | jq -c .

echo "=== 4. 09:30 · Consulta de coordinación ==="
C=$(curl -sS -f "$BASE_URL/api/v1/laboratorios/Lab-Redes-1/disponibilidad?fecha_hora=${FECHA}T09:30:00")
echo "$C" | jq -c '.resumen'
verificar "disponibles 09:30" 2 "$(echo "$C" | jq '.resumen.disponibles')"
verificar "en reparación 09:30" 1 "$(echo "$C" | jq '.resumen.en_reparacion')"

echo "=== 5. 10:30 · Técnico cierra la orden ==="
X=$(patch "/api/v1/ordenes/$ORDEN_ID/cerrar" "{\"responsable\":\"tecnico_1\",\"trabajo_realizado\":\"Cambio de fuente\",\"fecha_hora\":\"${FECHA}T10:30:00\"}")
echo "$X" | jq -c .
verificar "minutos de reparación" 90.0 "$(echo "$X" | jq '.tiempos.minutos_reparacion')"
verificar "minutos fuera de servicio" 150.0 "$(echo "$X" | jq '.tiempos.minutos_fuera_servicio')"

echo "=== 6. Repetición del cierre (idempotencia) ==="
Y=$(patch "/api/v1/ordenes/$ORDEN_ID/cerrar" "{\"responsable\":\"tecnico_1\",\"trabajo_realizado\":\"Cambio de fuente\",\"fecha_hora\":\"${FECHA}T10:30:00\"}")
echo "$Y" | jq -c .
verificar "cierre repetido procesado" false "$(echo "$Y" | jq '.procesado')"

echo "=== 7. Consulta final ==="
F=$(curl -sS -f "$BASE_URL/api/v1/laboratorios/Lab-Redes-1/disponibilidad")
echo "$F" | jq -c '.resumen'
verificar "disponibles al final" 3 "$(echo "$F" | jq '.resumen.disponibles')"
verificar "MTTR (solo terminadas)" 90.0 "$(echo "$F" | jq '.resumen.mttr_minutos')"
verificar "tablero: EQ-LAB1-01" '"disponible"' "$(echo "$F" | jq '.equipos[] | select(.id==1) | .estado_evaluado')"
verificar "ficha vs. bitácora (discrepancias)" 0 "$(curl -sS -f "$BASE_URL/api/v1/laboratorios/Lab-Redes-1/consistencia" | jq '.resumen.discrepancias')"

echo "=== 8. Bitácora en PostgreSQL ==="
psql_db -c "SELECT id, estado, responsable, fecha_hora FROM bitacora_ordenes WHERE orden_id = $ORDEN_ID ORDER BY fecha_hora, id;"
verificar "anotaciones de cierre" 1 "$(psql_db -At -c "SELECT COUNT(*) FROM bitacora_ordenes WHERE orden_id = $ORDEN_ID AND estado = 'cerrada';")"

if [[ $falla -eq 0 ]]; then echo "RESULTADO: la ficha se cumple completa."; else echo "RESULTADO: hay diferencias con lo esperado."; exit 1; fi
