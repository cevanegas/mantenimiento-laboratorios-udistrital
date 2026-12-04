#!/usr/bin/env bash
# Prueba de escalamiento: 4 corridas = {1 réplica, 2 réplicas} × {demanda baja, demanda alta}.
# Técnicos simulados actualizan órdenes (reportar→asignar→iniciar→cerrar) mientras coordinadores
# consultan la disponibilidad de Lab-Carga. Se modifica UN solo recurso (réplicas de la API);
# versión, datos iniciales (ops.sh datos antes de cada corrida) y carga se mantienen.
# Se muestrea la CPU por contenedor durante la carga, se cuentan en los logs las solicitudes
# de cada réplica y al final se verifica la ficha de cada equipo contra su bitácora.
# Uso: ./loadtest/run_scale_suite.sh [duracion_s=30] [tecnicos_baja=4] [tecnicos_alta=16] [coordinadores=2]
set -Eeuo pipefail
cd "$(dirname "$0")/.."

DUR="${1:-30}"; BAJA="${2:-4}"; ALTA="${3:-16}"; COORD="${4:-2}"
VERSION="$(git rev-parse --short HEAD 2>/dev/null || echo sin-git)"
OUT="dist/escalamiento/$(date -u +%Y%m%dT%H%M%SZ)"; mkdir -p "$OUT"
TABLA="$OUT/resultados.md"

{
  echo "# Resultados de escalamiento · versión \`$VERSION\` · $(date -u +%FT%TZ)"
  echo
  echo "Objetivo (SLO): consulta de disponibilidad p95 ≤ 300 ms, errores < 1 % y 0 discrepancias ficha/bitácora · $DUR s por corrida · $COORD coordinadores consultando."
  echo
  echo "| # | Capacidad | Técnicos | Actualizaciones/s | p95 actualización (ms) | Consultas/s | p50 / p95 consulta (ms) | Errores (%) | Órdenes cerradas | CPU máx. por contenedor | Solicitudes por réplica | Ficha = historial | ¿Cumple? |"
  echo "|---|---|---|---|---|---|---|---|---|---|---|---|---|"
} > "$TABLA"

corrida() { # corrida <n> <replicas> <workers>
  local n=$1 rep=$2 w=$3 t0 statsf jsonf
  ./scripts/ops.sh datos >/dev/null
  sleep 2
  t0="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  statsf="$OUT/run${n}_stats.txt"; jsonf="$OUT/run${n}_${rep}rep_${w}w.json"
  # Muestreo de CPU cada ~2 s mientras dura la carga
  local conts; conts=$(docker ps --format '{{.Names}}' | grep -E '^mant-(api-a|api-b|postgres)$' | tr '\n' ' ')
  ( end=$((SECONDS + DUR)); while (( SECONDS < end )); do
      docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' $conts 2>/dev/null || true
    done ) > "$statsf" &
  local spid=$!
  python3 loadtest/prueba_escala.py --url http://127.0.0.1:8080 --tecnicos "$w" --coordinadores "$COORD" --duration "$DUR" | tee "$jsonf"
  wait "$spid" || true
  local cpu req
  cpu=$(awk '{gsub("%","",$2); if ($2+0 > m[$1]) m[$1]=$2+0} END {for (k in m) printf "%s %.0f%%; ", k, m[k]}' "$statsf" | sed 's/mant-//g; s/; $//')
  req=""
  for c in mant-api-a mant-api-b; do
    docker ps --format '{{.Names}}' | grep -qx "$c" || continue
    req+="${c#mant-}=$(docker logs --since "$t0" "$c" 2>&1 | grep -c '"evento": "solicitud"' || true) "
  done
  python3 - "$jsonf" "$n" "$rep" "$w" "$cpu" "$req" >> "$TABLA" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); n, rep, w, cpu, req = sys.argv[2:7]
v = d["verificacion_final"]
cons = f"{v.get('coinciden')}/{v.get('equipos')}" if "equipos" in v else v.get("error", "?")
ok = d["consulta_p95_ms"] <= 300 and d["tasa_errores_pct"] < 1 and v.get("discrepancias") == 0
print(f"| {n} | {rep} réplica(s) | {w} | {d['actualizaciones_por_segundo']} | {d['actualizacion_p95_ms']} | {d['consultas_por_segundo']} | {d['consulta_p50_ms']} / {d['consulta_p95_ms']} | {d['tasa_errores_pct']} | {d['ordenes_cerradas']} | {cpu} | {req.strip()} | {cons} | {'Sí' if ok else 'No'} |")
PY
}

echo "=== Corridas 1 y 2: 1 réplica ==="
./scripts/ops.sh up 1
corrida 1 1 "$BAJA"
corrida 2 1 "$ALTA"

echo "=== Corridas 3 y 4: 2 réplicas ==="
./scripts/ops.sh up 2
corrida 3 2 "$BAJA"
corrida 4 2 "$ALTA"

echo "=== Comprobación funcional posterior (ficha) ==="
if ./scripts/test_ficha_curl.sh > "$OUT/ficha_post_escala.txt" 2>&1; then
  echo -e "\nComprobación funcional tras las corridas: **la ficha se cumple** (ver \`ficha_post_escala.txt\`)." >> "$TABLA"
else
  echo -e "\nComprobación funcional tras las corridas: **FALLÓ** (ver \`ficha_post_escala.txt\`)." >> "$TABLA"
fi
echo; cat "$TABLA"; echo; echo "Evidencias en $OUT"
