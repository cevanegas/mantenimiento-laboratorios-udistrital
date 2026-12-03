# Requisitos del Sistema - Mantenimiento de Laboratorios

## Requisitos Funcionales
- **RF-01 (Reporte de fallas):** El docente registra sede, laboratorio, equipo, tipo de falla, prioridad y hora de reporte. Un segundo reporte sobre un equipo con orden activa se vincula al mismo identificador de orden.
- **RF-02 (Asignación y seguimiento):** Coordinación asigna técnico y consulta órdenes pendientes ordenadas por prioridad. Cada transición (`abierta`, `asignada`, `en_reparacion`, `cerrada`) guarda fecha/hora y responsable.
- **RF-03 (Consulta por laboratorio y fecha/hora):** Coordinación consulta disponibilidad de equipos y órdenes pendientes para un laboratorio en una fecha/hora dada (presente o histórica).
- **RF-04 (Cierre y métricas de tiempo):** El técnico registra trabajo realizado al cerrar, devuelve el equipo a `disponible` y el sistema calcula tiempo de reparación (`cierre - inicio`), tiempo fuera de servicio (`cierre - reporte`) y MTTR (solo reparaciones cerradas).

## Requisitos No Funcionales y de Operación
- **RN-01 / RN-02 (Integridad e Idempotencia):** Prohibir transiciones inválidas y garantizar que un cierre repetido genere una única anotación en bitácora.
- **RN-03 (Concurrencia):** Manejar asignaciones simultáneas mediante bloqueo transaccional (`SELECT ... FOR UPDATE`).
- **RN-04 (Disponibilidad y recuperación):** SLI de disponibilidad en `/salud` y respaldo/restauración lógica verificada con `pg_dump -Fc`, `pg_restore` y `diff -u`.
- **RN-05 (Seguridad):** Credenciales fuera del repositorio (`.env`), consultas 100% parametrizadas con `psycopg` contra inyección SQL y control de dependencias fijadas en `requirements.txt`.
