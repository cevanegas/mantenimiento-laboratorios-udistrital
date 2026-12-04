# Cambios

## v1.1.0 · 2026-12-04
- **Corrección:** `api/pytest.ini` con `pythonpath = .`; sin él, `pytest` dentro del contenedor no encontraba el paquete `app`.
- **Corrección:** la consulta histórica ignora los eventos `reporte_vinculado`, que no cambian el estado del equipo (nueva prueba `PU-07`).
- **Observabilidad:** `X-Request-ID` generado por Caddy y registrado por la API en logs JSON; cabecera `X-Replica`; endpoint `/metricas`; versión (SHA) en `/salud`.
- **Operación:** `scripts/ops.sh` como punto único (preparar, env, up, migrar, datos, pruebas, ficha, escala, fallo, respaldo, traza, estado, down).
- **Pruebas:** la ficha por HTTP verifica cada resultado (incluida la asignación simultánea → 409); escalamiento con muestreo de CPU durante la carga, conteo por réplica y tabla automática; 3 casos de contrato y 2 unitarios nuevos.
- **Despliegue:** API como usuario no privilegiado con `HEALTHCHECK`; reinicio automático y rotación de logs en Compose; migraciones montadas en `/migrations`; contraseña aleatoria generada en la EC2.
- **CI:** ruff, pip-audit, pruebas con PostgreSQL, imagen y SBOM (SPDX) como artefacto.
- **Documentación:** README reestructurado, ADR con costo, responsabilidad de datos, consistencia y comunicación; guía de despliegue por SSH desde Windows.
- **Casos de prueba del enunciado:** matriz completa de cambios de estado (unitaria); la integración verifica el tablero y la consistencia; la prueba de escalamiento ahora simula técnicos actualizando órdenes mientras la coordinación consulta, mide actualizaciones/s y tiempos de consulta y verifica el estado final de cada equipo contra su historial (`/consistencia`, 40 equipos en `Lab-Carga`).
- **Herramientas:** PostgreSQL publicado solo en loopback de la EC2 para Navicat por túnel; configuraciones de PyCharm en `.run/`; consultas de apoyo `scripts/sql/consultas-demo.sql`; guía de MobaXterm, Navicat y PyCharm.
- Se restauran `.gitignore`, `.github/workflows/ci.yml` y `deploy/.env.example`, que no se habían subido.

## v1.0.0 · 2026-12-02
- Versión inicial generada con Gemini.
