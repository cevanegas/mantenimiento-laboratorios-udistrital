# Plan y matriz de pruebas · Mantenimiento de Laboratorios

**Versión evaluada:** registrar el SHA con `git rev-parse --short HEAD`. Los informes generados en la EC2 llevan el SHA en el nombre del archivo (`dist/pruebas/informe-pruebas-<sha>.txt`).

**Cómo se ejecutan**

| Nivel | Comando (desde la raíz del clon) | Evidencia generada |
| :--- | :--- | :--- |
| Unitarias + contrato + integración | `./scripts/ops.sh pruebas` | `dist/pruebas/informe-pruebas-<sha>.txt` (nombre de cada caso, resultado y versión Git) |
| Caso de la ficha por HTTP | `./scripts/ops.sh ficha` | `dist/ficha/ficha-<sha>.txt` (entradas, respuestas y verificaciones OK/FALLA) |
| Escalamiento (4 corridas) | `./scripts/ops.sh escala` | `dist/escalamiento/<fecha>/resultados.md` + JSON y CPU de cada corrida |
| Fallo controlado | `./scripts/ops.sh fallo` | `dist/fallo/fallo-<fecha>.txt` |
| Respaldo y restauración | `./scripts/ops.sh respaldo` | `dist/respaldo-XXXX/` (dump, CSV origen/restaurada, `diff`) |
| CI (GitHub Actions) | automático en cada push a `main` | `informe-pruebas.xml` y `sbom.spdx.json` como artefactos del flujo |

La prueba de integración reinicia la base con los tres equipos de la ficha (base limpia): repetirla debe dar el mismo resultado.

## 0. Casos de prueba exigidos (proyectos 4 y 5 · Mantenimiento de laboratorios)

| Caso del enunciado | Dónde se cubre | Qué se comprueba |
| :--- | :--- | :--- |
| **Unitaria:** verificar cada cambio de estado de la orden y probar un cierre repetido; con las horas de la ficha, 90 min de reparación y 150 fuera de servicio | `api/tests/unit/test_reglas_negocio.py` (PU-01 a PU-09) | Matriz completa de 16 pares origen → destino (solo 3 válidos), `cerrada → cerrada` rechazado, 90.0 / 150.0 min |
| **Integración:** registrar la falla, asignar la orden y cerrarla mediante la API; la bitácora contiene un solo cierre y el tablero muestra el equipo disponible | `api/tests/integration/test_flujo_ficha.py` (PI-01) y `scripts/test_ficha_curl.sh` (PF-02) | Cierre repetido con `procesado:false`, `COUNT(*) = 1` de `cerrada` en PostgreSQL, equipo `disponible` en `/disponibilidad`, 0 discrepancias ficha/bitácora |
| **Escalamiento:** simular la actualización de órdenes por varios técnicos mientras la coordinación consulta la disponibilidad; comparar actualizaciones por segundo y tiempos de consulta; verificar el estado final de cada equipo con su historial | `loadtest/prueba_escala.py` + `loadtest/run_scale_suite.sh` (PE-01) | Actualizaciones/s y p95, consultas/s y p50/p95, y `/consistencia` de los 40 equipos de `Lab-Carga` al final de cada corrida |

## 1. Matriz de casos

| ID | Nivel | Requisito | Caso | Datos de entrada | Resultado esperado | Resultado obtenido (ensayo 2026-12-04) | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| PU-01 | Unitaria | RF-02 / RN-01 | Transiciones válidas (caso habitual) | `abierta → asignada → en_reparacion → cerrada` | `True` en todas | `True` | Aprobado |
| PU-02 | Unitaria | RN-02 | Transición inválida y cierre repetido (límite) | `abierta → cerrada`, `cerrada → cerrada` | `False` | `False` | Aprobado |
| PU-03 | Unitaria | RF-04 | Tiempos de la ficha | Reporte 08:00, inicio 09:00, cierre 10:30 | 90 min reparación, 150 min fuera de servicio | 90.0 / 150.0 | Aprobado |
| PU-04 | Unitaria | RF-04 | Orden abierta sin tiempos (límite) | Sin inicio ni cierre | Ambos `None` | `None` | Aprobado |
| PU-05 | Unitaria | RF-04 | MTTR solo con reparaciones terminadas | `[]`, `[90]`, `[90, 30]` | `None`, 90, 60 | `None`, 90, 60 | Aprobado |
| PU-06 | Unitaria | RF-03 | Reconstrucción histórica desde bitácora | Eventos 08:00–10:30; consultas 07:50, 08:30, 09:30, 10:30 | disponible, falla_reportada, en_reparacion, disponible | Igual | Aprobado |
| PU-07 | Unitaria | RF-01 / RF-03 | Segundo reporte durante la reparación (límite) | `reporte_vinculado` a las 09:10; consulta 09:30 | `en_reparacion` | `en_reparacion` | Aprobado |
| PU-08 | Unitaria | RF-04 | Cierre anterior al reporte (límite) | Reporte 10:00, cierre 09:00 | `ValueError` | `ValueError` | Aprobado |
| PU-09 | Unitaria | RF-02 / RN-01 | Matriz de cambios de estado (16 pares) + estado desconocido | Todos los pares de `abierta`, `asignada`, `en_reparacion`, `cerrada` | Solo 3 válidos; el resto y los estados desconocidos se rechazan | Conforme (17 casos) | Aprobado |
| PC-01 | Contrato | RA5 | Endpoints publicados en OpenAPI | `GET /openapi.json` | 10 rutas requeridas presentes | Presentes | Aprobado |
| PC-02 | Contrato | RF-01 | Esquema del reporte de falla | `ReporteFallaIn` | Campos obligatorios y patrón de prioridad | Conforme | Aprobado |
| PC-03 | Contrato | RN-05 | Prioridad fuera del dominio | `prioridad = "urgentisima"` | HTTP 422 sin tocar la base | 422 | Aprobado |
| PI-01 | Integración | RF-01..RF-04 | Ficha completa por la API + vínculo + idempotencia | 3 equipos; 08:00, 08:15, 09:00, 10:30 (×2) | 09:30: 2 disp. / 1 en rep.; final 3 disp. y EQ-LAB1-01 `disponible` en el tablero; 90/150; MTTR 90; 1 cierre en BD; 0 discrepancias | Conforme | Aprobado |
| PF-01 | Funcional HTTP | RF-02 / RN-03 | Asignación repetida simultánea | Segunda asignación de la misma orden | HTTP 409 | 409 | Aprobado |
| PF-02 | Funcional HTTP | Ficha | Script `test_ficha_curl.sh` | Datos de la ficha | Todas las verificaciones OK | 11/11 OK | Aprobado |
| PE-01 | Escalamiento | Caso del enunciado | Técnicos actualizando órdenes + coordinación consultando | 4 técnicos + 2 coordinadores, 8 s (ensayo local) | 0 errores y 40/40 equipos coinciden con su historial | 195 act/s, consulta p95 60 ms, 0 errores, 40/40 | Aprobado (local) |

> Ensayo del 2026-12-04 ejecutado con PostgreSQL 16 y la API en un entorno Linux local (29 pruebas pytest aprobadas). **[PENDIENTE: repetir en la EC2 del sandbox y reemplazar esta columna por la salida de `./scripts/ops.sh pruebas` y `./scripts/ops.sh ficha`.]**

## 2. Prueba de escalamiento

- **Operación evaluada:** técnicos simulados ejecutan el ciclo completo de órdenes (reportar → asignar → iniciar → cerrar) sobre sus propios equipos de `Lab-Carga` (40 equipos, `migrations/003_carga.sql`), mientras coordinadores simulados consultan la disponibilidad de ese laboratorio (alternando consulta actual e histórica).
- **Objetivo medible:** consulta de disponibilidad con `p95 ≤ 300 ms`, errores `< 1 %` y **0 discrepancias** entre la ficha y el historial de cada equipo al final.
- **Recurso modificado:** número de réplicas de la API (1 → 2 detrás de Caddy). Se conservan versión, datos iniciales (`ops.sh datos` antes de cada corrida) y carga.
- **Niveles de demanda:** 4 y 16 técnicos con 2 coordinadores, 30 s por corrida.
- **Lecturas y escrituras:** cada orden son 4 escrituras; la proporción real de consultas/actualizaciones sale de la tabla (columnas consultas/s y actualizaciones/s).

La tabla la genera el script en `dist/escalamiento/<fecha>/resultados.md`. Copiarla aquí:

| # | Capacidad | Técnicos | Actualizaciones/s | p95 actualización (ms) | Consultas/s | p50 / p95 consulta (ms) | Errores (%) | Órdenes cerradas | CPU máx. por contenedor | Solicitudes por réplica | Ficha = historial | ¿Cumple? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 réplica | 4 | [PEGAR] | | | | | | | | | |
| 2 | 1 réplica | 16 | [PEGAR] | | | | | | | | | |
| 3 | 2 réplicas | 4 | [PEGAR] | | | | | | | | | |
| 4 | 2 réplicas | 16 | [PEGAR] | | | | | | | | | |

**Conclusión:** [PENDIENTE: ¿se cumplió el objetivo? ¿cuánto cambiaron las actualizaciones/s y el p95 de consulta con la segunda réplica? ¿cuál fue el recurso limitante (CPU de la API, CPU de PostgreSQL o bloqueos de escritura)?]
