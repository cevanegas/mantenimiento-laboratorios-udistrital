# Registro de Uso de Herramientas de IA (RA6)

En cumplimiento del Resultado de Aprendizaje RA6, se deja constancia del uso asistido de inteligencia artificial durante el desarrollo del proyecto:

| Tarea asistida | Revisión realizada por el equipo | Prueba de verificación aplicada |
| :--- | :--- | :--- |
| Estructura inicial del esquema SQL (`migrations/001_init.sql`) y restricciones de idempotencia | Revisión manual de llaves foráneas, tipos `TIMESTAMP` e índice único parcial `uq_bitacora_cierre_unico`. | Ejecución en PostgreSQL 16 y prueba de cierre repetido (`PI-01`). |
| Borrador de endpoints FastAPI y lógica de dominio (`domain.py`, `main.py`) | Verificación de consultas parametrizadas, bloqueos `FOR UPDATE` y reglas exactas de la ficha (`90 min` / `150 min`). | Ejecución de `pytest` (unitarias, integración y contrato) y script `test_ficha_curl.sh`. |
| Plantilla de scripts de carga y respaldo (`prueba_escala.py`, `backup_restore_verify.sh`) | Validación de parámetros de AWS Academy (`gp2`, `t3.small`, `LabInstanceProfile`) y puertos locales. | Ejecución directa en el sandbox de AWS Academy y verificación `diff -u` con código `0`. |

**Protección de información y licencias:** No se compartieron credenciales reales, datos personales ni secretos institucionales. Todas las reservas y usuarios utilizados son ficticios. Las dependencias empleadas (`FastAPI`, `PostgreSQL`, `Caddy`, `pytest`) cuentan con licencias permisivas de código abierto (MIT / PostgreSQL / Apache 2.0).
