# Cambios

## v1.2.1 · 2026-12-04
- **Datos de demostración:** `migrations/004_demo_laboratorios.sql` (3 laboratorios en 3 sedes, 19 equipos) y `scripts/poblar_demo.py`, que genera órdenes realistas **a través de la API** (reportes, vínculos, asignación, reparación y cierre en orden cronológico, con órdenes pendientes al final). Comando: `./scripts/ops.sh poblar [--dias N] [--semilla S]`.
- **Consultas SQL:** verificación de transaccionalidad (`xmin`), índice único de cierre, restricciones y bloqueo `FOR UPDATE`.

## v1.2.0 · 2026-12-04
- **Interfaz:** tablero por laboratorio con resumen de todos los laboratorios, indicadores (disponibles, fallas, en reparación, MTTR, pendientes), tarjetas de equipos con su estado, tabla de órdenes con **solo las acciones válidas para su estado**, historial con línea de tiempo y tiempos de reparación vs. fuera de servicio, vista histórica a una fecha/hora, botón para probar la idempotencia del cierre y modo "horas de la ficha".
- **API:** `GET /api/v1/laboratorios` y `GET /api/v1/ordenes`; validación de coherencia temporal (422 si una acción tiene una hora anterior al último cambio de la orden o del equipo) y mensajes de 409 explicativos.
- **Pruebas:** nueva integración `PI-02` (acciones fuera de orden y horas incoherentes); contrato con 11 rutas.
- **Evidencias:** resultados del sandbox (escalamiento, fallo controlado, respaldo) en el plan de pruebas y en el documento de operación.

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
