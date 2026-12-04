#!/usr/bin/env bash
# Punto único de operación del proyecto en la EC2 (AWS Academy) o en cualquier Linux con Docker.
# Ejecutar SIEMPRE desde la raíz del clon:  ./scripts/ops.sh <comando>
#
#   preparar        Instala Docker, Compose, git, jq y python3 (Ubuntu 24.04). Solo la primera vez.
#   env             Crea deploy/.env con una contraseña aleatoria (nunca se sube a Git).
#   up [1|2]        Construye y levanta 1 réplica (por defecto) o 2 réplicas detrás de Caddy.
#   migrar          Aplica migrations/001_init.sql (idempotente).
#   datos           Reinicia datos: 3 equipos de la ficha (Lab-Redes-1) + 40 de carga (Lab-Carga).
#   poblar [--dias N]  Crea 3 laboratorios de demostración y genera órdenes realistas por la API.
#   pruebas         Unitarias + contrato + integración dentro del contenedor; guarda informe con el SHA.
#   ficha           Ejecuta el caso de la ficha (08:00 → 10:30) por HTTP y guarda la evidencia.
#   escala          Ejecuta las 4 corridas (1 y 2 réplicas × carga baja y alta) y genera la tabla.
#   fallo           Fallo controlado de PostgreSQL: 503, logs, recuperación y persistencia.
#   respaldo        pg_dump → pg_restore en base separada → diff de la bitácora.
#   consistencia [lab]  Compara ficha vs. bitácora por equipo (por defecto Lab-Redes-1).
#   traza <id>      Sigue una solicitud por su X-Request-ID en Caddy y en las réplicas.
#   estado          Contenedores, versión desplegada, salud y consumo de recursos.
#   logs            Últimas líneas de todos los servicios.
#   down            Detiene y elimina contenedores y volumen (retiro de recursos).
set -Eeuo pipefail

cd "$(dirname "$0")/.."
ENV_FILE=deploy/.env
BASE=(-f deploy/docker-compose.yml)
SCALE=(-f deploy/docker-compose.yml -f deploy/docker-compose.scale.yml)
URL="${BASE_URL:-http://127.0.0.1:8080}"

version() { git rev-parse --short HEAD 2>/dev/null || echo "sin-git"; }
export APP_VERSION="$(version)"

dc() { docker compose --env-file "$ENV_FILE" "$@"; }
modo_actual() { docker ps --format '{{.Names}}' | grep -qx mant-api-b && echo 2 || echo 1; }
dc_actual() { if [[ "$(modo_actual)" == 2 ]]; then dc "${SCALE[@]}" "$@"; else dc "${BASE[@]}" "$@"; fi; }
psql_db() { docker exec -i mant-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' sh "$@"; }
esperar_salud() {
  for _ in $(seq 1 40); do curl -fsS "$URL/salud" >/dev/null 2>&1 && return 0; sleep 2; done
  echo "La API no respondió en $URL/salud" >&2; return 1
}
requiere_env() { [[ -f "$ENV_FILE" ]] || { echo "Falta $ENV_FILE. Ejecute: ./scripts/ops.sh env" >&2; exit 1; }; }

cmd="${1:-ayuda}"; shift || true
case "$cmd" in
  preparar)
    . /etc/os-release
    [[ "$ID" == ubuntu ]] || { echo "Este paso está pensado para Ubuntu (detectado: $ID)"; exit 1; }
    sudo apt-get -o DPkg::Lock::Timeout=120 update
    sudo apt-get -o DPkg::Lock::Timeout=120 install -y docker.io docker-compose-v2 git curl jq python3 openssl
    sudo systemctl enable --now docker
    sudo usermod -aG docker "$USER"
    echo "Listo. Cierre la sesión SSH y vuelva a entrar (o ejecute 'newgrp docker') para usar docker sin sudo."
    ;;

  env)
    if [[ -f "$ENV_FILE" ]]; then echo "$ENV_FILE ya existe; no se modifica."; exit 0; fi
    umask 077
    pw="$(openssl rand -hex 16)"
    cat > "$ENV_FILE" <<EOF
POSTGRES_USER=curso
POSTGRES_PASSWORD=$pw
POSTGRES_DB=mantenimiento
DATABASE_URL=postgresql://curso:$pw@postgres:5432/mantenimiento
EOF
    echo "Creado $ENV_FILE (permisos 600, ignorado por Git)."
    ;;

  up)
    requiere_env
    replicas="${1:-1}"
    if [[ "$replicas" == 2 ]]; then f=("${SCALE[@]}"); else f=("${BASE[@]}"); fi
    dc "${f[@]}" up -d --build --remove-orphans
    esperar_salud
    echo "Versión desplegada: $APP_VERSION  ·  réplicas: $replicas"
    curl -fsS "$URL/salud"; echo
    ;;

  migrar)
    psql_db -f /migrations/001_init.sql
    ;;

  datos)
    psql_db -q -f /migrations/002_seed.sql
    psql_db -q -f /migrations/003_carga.sql
    psql_db -c "SELECT laboratorio, count(*) AS equipos, count(*) FILTER (WHERE estado_actual='disponible') AS disponibles FROM equipos GROUP BY 1 ORDER BY 1;"
    ;;

  poblar)
    psql_db -q -f /migrations/004_demo_laboratorios.sql
    python3 scripts/poblar_demo.py --url "$URL" "$@"
    ;;

  pruebas)
    out="dist/pruebas"; mkdir -p "$out"
    informe="$out/informe-pruebas-$APP_VERSION.txt"
    {
      echo "Versión Git evaluada: $APP_VERSION ($(git rev-parse HEAD 2>/dev/null || echo sin-git))"
      echo "Fecha (UTC): $(date -u +%FT%TZ)"
      echo "=== Unitarias y contrato ==="
      docker exec mant-api-a pytest -v tests/unit tests/contract
      echo "=== Integración (reinicia la base con los 3 equipos de la ficha) ==="
      docker exec mant-api-a pytest -v tests/integration
    } 2>&1 | tee "$informe"
    echo "Informe: $informe"
    ;;

  ficha)
    out="dist/ficha"; mkdir -p "$out"
    ./scripts/test_ficha_curl.sh 2>&1 | tee "$out/ficha-$APP_VERSION.txt"
    ;;

  escala)
    ./loadtest/run_scale_suite.sh "$@"
    ;;

  fallo)
    out="dist/fallo"; mkdir -p "$out"; f="$out/fallo-$(date -u +%Y%m%dT%H%M%SZ).txt"
    {
      echo "Versión: $APP_VERSION"
      echo "--- Antes del fallo"
      psql_db -At -c "SELECT 'ordenes=' || count(*) FROM ordenes; SELECT 'bitacora=' || count(*) FROM bitacora_ordenes;"
      curl -sS -o /dev/null -w 'salud HTTP %{http_code} en %{time_total}s\n' "$URL/salud"
      echo "--- Deteniendo PostgreSQL a las $(date -u +%T) UTC"
      dc_actual stop postgres
      curl -sS --max-time 15 -o /dev/null -w 'salud HTTP %{http_code} en %{time_total}s\n' "$URL/salud" || true
      curl -sS --max-time 15 -o /dev/null -w 'disponibilidad HTTP %{http_code} en %{time_total}s\n' \
        "$URL/api/v1/laboratorios/Lab-Redes-1/disponibilidad" || true
      echo "--- Logs de la API durante el fallo"
      docker logs --since 1m mant-api-a 2>&1 | tail -n 8
      echo "--- Reiniciando PostgreSQL a las $(date -u +%T) UTC"
      dc_actual up -d --wait postgres
      t0=$(date +%s); esperar_salud; echo "API recuperada en $(( $(date +%s) - t0 )) s"
      curl -sS -o /dev/null -w 'salud HTTP %{http_code}\n' "$URL/salud"
      echo "--- Después de la recuperación (los conteos deben coincidir: persistencia en volumen pgdata)"
      psql_db -At -c "SELECT 'ordenes=' || count(*) FROM ordenes; SELECT 'bitacora=' || count(*) FROM bitacora_ordenes;"
    } 2>&1 | tee "$f"
    echo "Evidencia: $f"
    ;;

  respaldo)
    ./scripts/backup_restore_verify.sh
    ;;

  consistencia)
    curl -fsS "$URL/api/v1/laboratorios/${1:-Lab-Redes-1}/consistencia" | jq '{laboratorio, resumen}'
    ;;

  traza)
    id="${1:?Uso: ./scripts/ops.sh traza <X-Request-ID>}"
    for c in mant-caddy mant-api-a mant-api-b; do
      docker ps --format '{{.Names}}' | grep -qx "$c" || continue
      echo "=== $c"; docker logs "$c" 2>&1 | grep -F "$id" || echo "(sin coincidencias)"
    done
    ;;

  estado)
    dc_actual ps
    echo "Versión del código: $APP_VERSION"
    curl -fsS "$URL/salud" && echo
    docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'
    df -h / | tail -n 1
    ;;

  logs)
    dc_actual logs --tail "${1:-40}"
    ;;

  down)
    dc "${SCALE[@]}" down -v --remove-orphans
    ;;

  *)
    sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
    ;;
esac
