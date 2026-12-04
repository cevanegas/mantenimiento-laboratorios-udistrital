# Evidencias de operación, seguridad y escalamiento (RA8 y RA9)

## 1. Indicador y objetivo de servicio
- **SLI:** porcentaje de respuestas 2xx y latencia p95 de `GET /api/v1/laboratorios/{lab}/disponibilidad`.
- **Objetivo (SLO) de la prueba:** p95 ≤ 300 ms y errores < 1 % con la carga definida en el plan de pruebas.
- **Dónde se observa:** salida de `loadtest/prueba_escala.py`, `GET /metricas` (contadores y latencia media por ruta y por réplica) y logs JSON de Caddy y de la API.

## 2. Seguir una solicitud en registros, métricas y traza
Caddy genera un `X-Request-ID` por solicitud y lo reenvía a la réplica; la API lo devuelve en la respuesta junto con `X-Replica` y escribe una línea JSON con `request_id`, ruta, estado HTTP y duración.

```bash
curl -sS -D - -o /dev/null http://127.0.0.1:8080/api/v1/laboratorios/Lab-Redes-1/disponibilidad | grep -i '^x-'
./scripts/ops.sh traza <valor de X-Request-ID>      # aparece en mant-caddy y en la réplica que atendió
curl -sS http://127.0.0.1:8080/metricas | jq       # contadores de la réplica que responde
```

Evidencia: [PEGAR el X-Request-ID y las líneas encontradas en Caddy y en la API].

## 3. Fallo controlado y recuperación
`./scripts/ops.sh fallo` detiene PostgreSQL, registra el código HTTP y el tiempo de `/salud` y de la consulta de disponibilidad, muestra los logs de la API, reinicia PostgreSQL, mide el tiempo de recuperación y compara los conteos de `ordenes` y `bitacora_ordenes` antes y después (persistencia en el volumen `pgdata`).

Resultado en el sandbox (versión `3adef74`, evidencia `dist/fallo/fallo-20261204T231103Z.txt`):

| Momento | `/salud` | Conteos (órdenes / bitácora) |
| :--- | :--- | :--- |
| Antes del fallo | 200 | [ver archivo de evidencia] |
| Durante el fallo (PostgreSQL detenido) | 503 "Base de datos no disponible" | — |
| Después: API recuperada en 0 s tras `healthy` de PostgreSQL | 200 | 2 / 8, iguales a los de antes: persistencia en el volumen `pgdata` |

Además se verifica el reinicio de las réplicas sin pérdida de datos: `docker compose ... up -d --no-deps --force-recreate api_a caddy` y repetir la consulta.

## 4. Respaldo y restauración
`./scripts/ops.sh respaldo` detiene las API, exporta la bitácora a CSV, ejecuta `pg_dump -Fc`, restaura en una base nueva con `pg_restore --single-transaction`, mide su duración y compara ambos CSV con `diff -u` (código de salida 0 = filas idénticas).

Resultado en el sandbox: **8 filas idénticas** en `mantenimiento_restaurada_20261204231110`; `pg_restore` tardó **0.14 s**.

## 5. Amenaza documentada y control (RA9)
- **Amenaza:** inyección SQL a través de `{laboratorio}` o de los campos libres (`tipo_falla`, `trabajo_realizado`, `responsable`).
- **Control:** 100 % de consultas parametrizadas (`%s` en `psycopg`, nunca concatenación) y validación de entrada con Pydantic (longitudes y patrón de prioridad).
- **Prueba del control:**

```bash
curl -sS -o /dev/null -w '%{http_code}\n' \
  "http://127.0.0.1:8080/api/v1/laboratorios/Lab-Redes-1'%20OR%20'1'='1/disponibilidad"   # esperado 404
curl -sS -X POST http://127.0.0.1:8080/api/v1/ordenes -H 'Content-Type: application/json' \
  -d '{"equipo_id":1,"tipo_falla":"x'"'"'); DROP TABLE equipos;--","prioridad":"alta","responsable":"docente_1"}' | jq
docker exec mant-postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) FROM equipos"'   # sigue habiendo 3 equipos; el texto quedó guardado literal en la orden o la bitácora
```

- **Superficie expuesta:** solo Caddy publica el puerto 8080 y lo hace en `127.0.0.1`; PostgreSQL solo se publica en `127.0.0.1` de la EC2 (acceso administrativo por túnel SSH) y la API no publica puertos. El grupo de seguridad de la EC2 solo admite TCP 22 desde la IP del equipo. La API corre como usuario no privilegiado (UID 10001).
- **Secretos:** `deploy/.env` se genera en la EC2 con contraseña aleatoria (`./scripts/ops.sh env`), tiene permisos 600 y está en `.gitignore`. El repositorio solo contiene `deploy/.env.example` con valores ficticios.

## 6. Dependencias e inventario de componentes (SBOM)
- Versiones fijadas en `api/requirements.txt` (`fastapi==0.115.6`, `uvicorn==0.32.1`, `psycopg[binary]==3.2.3`, `pydantic==2.10.3`, `pytest==8.3.4`, `httpx==0.28.1`) e imágenes base `python:3.12-slim`, `postgres:16-alpine`, `caddy:2-alpine`.
- El flujo de CI ejecuta `pip-audit` sobre las dependencias y genera `sbom.spdx.json` de la imagen de la API como artefacto descargable.
- Licencias: FastAPI, Pydantic, Uvicorn, httpx (MIT/BSD); psycopg (LGPL-3.0, uso como biblioteca sin modificar); PostgreSQL (PostgreSQL License); Caddy (Apache 2.0).
