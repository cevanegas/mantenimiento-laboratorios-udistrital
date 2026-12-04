# Plan y matriz de pruebas · Mantenimiento de Laboratorios

**Versión evaluada:** `3adef74` (tag `v1.1.0`). Los informes generados en la EC2 llevan el SHA en el nombre del archivo (`dist/pruebas/informe-pruebas-<sha>.txt`).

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
| PC-01 | Contrato | RA5 | Endpoints publicados en OpenAPI | `GET /openapi.json` | 11 rutas requeridas presentes | Presentes | Aprobado |
| PC-02 | Contrato | RF-01 | Esquema del reporte de falla | `ReporteFallaIn` | Campos obligatorios y patrón de prioridad | Conforme | Aprobado |
| PC-03 | Contrato | RN-05 | Prioridad fuera del dominio | `prioridad = "urgentisima"` | HTTP 422 sin tocar la base | 422 | Aprobado |
| PI-01 | Integración | RF-01..RF-04 | Ficha completa por la API + vínculo + idempotencia | 3 equipos; 08:00, 08:15, 09:00, 10:30 (×2) | 09:30: 2 disp. / 1 en rep.; final 3 disp. y EQ-LAB1-01 `disponible` en el tablero; 90/150; MTTR 90; 1 cierre en BD; 0 discrepancias | Conforme | Aprobado |
| PI-02 | Integración | RN-01 / RN-02 | Acciones fuera de orden y horas incoherentes | Iniciar sin asignar; asignar con hora anterior al reporte | 409 y 422 con mensaje explicativo; el tablero lista la orden abierta | Conforme | Aprobado |
| PF-01 | Funcional HTTP | RF-02 / RN-03 | Asignación repetida simultánea | Segunda asignación de la misma orden | HTTP 409 | 409 | Aprobado |
| PF-02 | Funcional HTTP | Ficha | Script `test_ficha_curl.sh` | Datos de la ficha | Todas las verificaciones OK | 11/11 OK | Aprobado |
| PE-01 | Escalamiento | Caso del enunciado | Técnicos actualizando órdenes + coordinación consultando | 4 y 16 técnicos + 2 coordinadores, 1 y 2 réplicas, 30 s (sandbox) | 0 errores y 40/40 equipos coinciden con su historial | 0 errores y 40/40 en las 4 corridas; p95 de consulta 264–838 ms (ver sección 2) | Aprobado (integridad); objetivo de latencia solo con demanda baja |

> Resultados confirmados en la EC2 del sandbox con la versión `3adef74`: `./scripts/ops.sh pruebas` (informe `dist/pruebas/informe-pruebas-3adef74.txt`) y `./scripts/ops.sh ficha` con las 11 verificaciones en OK. Ensayo previo en Linux local: 29 pruebas aprobadas.

## 2. Prueba de escalamiento

- **Operación evaluada:** técnicos simulados ejecutan el ciclo completo de órdenes (reportar → asignar → iniciar → cerrar) sobre sus propios equipos de `Lab-Carga` (40 equipos, `migrations/003_carga.sql`), mientras coordinadores simulados consultan la disponibilidad de ese laboratorio (alternando consulta actual e histórica).
- **Objetivo medible:** consulta de disponibilidad con `p95 ≤ 300 ms`, errores `< 1 %` y **0 discrepancias** entre la ficha y el historial de cada equipo al final.
- **Recurso modificado:** número de réplicas de la API (1 → 2 detrás de Caddy). Se conservan versión, datos iniciales (`ops.sh datos` antes de cada corrida) y carga.
- **Niveles de demanda:** 4 y 16 técnicos con 2 coordinadores, 30 s por corrida.
- **Lecturas y escrituras:** cada orden son 4 escrituras; la proporción real de consultas/actualizaciones sale de la tabla (columnas consultas/s y actualizaciones/s).

La tabla la genera el script en `dist/escalamiento/<fecha>/resultados.md`. Copiarla aquí:

Resultados en la EC2 del sandbox (`t3.small`, 2 vCPU, 2 GiB) · versión `3adef74` · 2026-12-04T23:01Z · 30 s por corrida · 2 coordinadores consultando:

| # | Capacidad | Técnicos | Actualizaciones/s | p95 actualización (ms) | Consultas/s | p50 / p95 consulta (ms) | Errores (%) | Órdenes cerradas | CPU máx. por contenedor | Solicitudes por réplica | Ficha = historial | ¿Cumple? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 réplica | 4 | 33.75 | 165.53 | 11.71 | 152.02 / 263.74 | 0.0 | 255 | postgres 107 %; api-a 123 % | api-a=1379 | 40/40 | Sí |
| 2 | 1 réplica | 16 | 44.84 | 468.66 | 3.78 | 495.98 / 803.96 | 0.0 | 344 | postgres 96 %; api-a 104 % | api-a=1496 | 40/40 | No |
| 3 | 2 réplicas | 4 | 33.19 | 174.51 | 11.11 | 167.47 / 300.19 | 0.0 | 251 | api-b 57 %; postgres 95 %; api-a 65 % | api-a=677 api-b=677 | 40/40 | No (al límite) |
| 4 | 2 réplicas | 16 | 41.82 | 570.78 | 3.67 | 492.68 / 838.49 | 0.0 | 322 | api-b 73 %; postgres 96 %; api-a 61 % | api-a=708 api-b=708 | 40/40 | No |

Comprobación funcional tras las cuatro corridas: la ficha se cumple (`ficha_post_escala.txt`).

**Conclusión:**
- **Integridad:** en las cuatro corridas hubo 0 errores, 0 conflictos y los 40 equipos coincidieron con su historial. Las transacciones con `FOR UPDATE` mantienen la ficha y la bitácora consistentes aun con 16 técnicos concurrentes.
- **Objetivo:** se cumple solo con demanda baja y 1 réplica (p95 de consulta 264 ms). Con 16 técnicos, el p95 sube a ~800 ms y las actualizaciones/s apenas pasan de 33.8 a 44.8 aunque la demanda se cuadruplica: el sistema está saturado.
- **Efecto de la segunda réplica:** ninguno. Caddy repartió exactamente la mitad de las solicitudes a cada réplica (677/677 y 708/708), pero las cifras quedaron iguales o algo peores: la CPU total de las API se mantuvo (123 % con una réplica frente a 65 % + 57 % con dos) y PostgreSQL siguió cerca del 100 % de un núcleo.
- **Recurso limitante:** la CPU de la única `t3.small` (2 vCPU), compartida por PostgreSQL y las réplicas de la API. Duplicar réplicas en la misma máquina no agrega capacidad. Además, la consulta histórica de disponibilidad hace una consulta por equipo (40 por solicitud en `Lab-Carga`), lo que carga a PostgreSQL.
- **Decisión:** la carga no justifica Kubernetes ni más réplicas en el mismo nodo. Las siguientes mejoras, en orden de costo: (1) reemplazar la consulta por equipo por una sola consulta con `DISTINCT ON`/`LATERAL`, como la de `/consistencia`; (2) escalar verticalmente (`t3.medium`); (3) separar PostgreSQL en otra instancia o en RDS antes de escalar las API horizontalmente.
