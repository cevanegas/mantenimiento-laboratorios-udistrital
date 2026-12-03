# Plan y Matriz de Pruebas - Mantenimiento de Laboratorios

**Versión evaluada:** `v1.0.0` (registrar hash con `git rev-parse --short HEAD` tras el commit final).

## 1. Matriz de Casos de Prueba (Unitarias, Integración y Contrato)

| ID | Nivel | Requisito | Caso de Prueba | Datos de Entrada | Resultado Esperado | Resultado Obtenido | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **PU-01** | Unitaria | RF-02 / RN-01 | Transiciones válidas de estado | `abierta -> asignada -> en_reparacion -> cerrada` | Todas retornan `True` | Todas retornan `True` | Aprobado |
| **PU-02** | Unitaria | RN-02 | Transición inválida y cierre repetido | `abierta -> cerrada` y `cerrada -> cerrada` | Retornan `False` | Retornan `False` | Aprobado |
| **PU-03** | Unitaria | RF-04 / RN-03 | Cálculo de tiempos de la ficha | Reporte `08:00`, inicio `09:00`, cierre `10:30` | Reparación: `90.0 min`, Fuera de servicio: `150.0 min` | `90.0 min` y `150.0 min` | Aprobado |
| **PU-04** | Unitaria | RN-04 | MTTR sin reparaciones terminadas | Lista vacía `[]` | Retorna `None` (mostrado como `"sin datos"`) | `None` | Aprobado |
| **PU-05** | Unitaria | RF-03 / RN-05 | Reconstrucción histórica desde bitácora | Eventos `08:00`, `08:15`, `09:00`, `10:30`; consulta `09:30` | Estado a las `09:30`: `en_reparacion` | `en_reparacion` | Aprobado |
| **PI-01** | Integración | RF-01..RF-04 | Flujo completo de ficha + vinculación + idempotencia | 3 equipos, falla `08:00`, asign. `08:15`, inicio `09:00`, cierre `10:30` (x2) | A las `09:30`: 2 disp / 1 en rep; final: 3 disp, `90m`/`150m`, `1` cierre en BD | Validado en PostgreSQL y API | Aprobado |
| **PC-01** | Contrato | RA5 | Esquema OpenAPI de endpoints | `GET /openapi.json` | Presencia de `/salud`, `/api/v1/ordenes`, `/asignar`, `/iniciar`, `/cerrar`, `/disponibilidad` | Contrato válido `200 OK` | Aprobado |

## 2. Plantilla de Resultados de Escalamiento (AWS Academy)

**Objetivo medible (SLO):** Latencia `p95 <= 300 ms` y tasa de errores `< 1%` con mezcla 70% consultas / 30% escrituras durante 30 segundos por corrida.

| Ejecución | Capacidad | Carga (Workers / Duración) | Ops/s | Latencia p95 (ms) | Tasa errores (%) | CPU por réplica | Consistencia final |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | 1 réplica (`api_a`) | 10 workers / 30 s | *(pegar salida run1)* | *(ms)* | *(0%)* | *(%)* | OK |
| 2 | 1 réplica (`api_a`) | 30 workers / 30 s | *(pegar salida run2)* | *(ms)* | *(0%)* | *(%)* | OK |
| 3 | 2 réplicas (`api_a`, `api_b`) | 10 workers / 30 s | *(pegar salida run3)* | *(ms)* | *(0%)* | *(%)* | OK |
| 4 | 2 réplicas (`api_a`, `api_b`) | 30 workers / 30 s | *(pegar salida run4)* | *(ms)* | *(0%)* | *(%)* | OK |
