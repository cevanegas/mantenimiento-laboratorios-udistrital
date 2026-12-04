# Registro de Uso de Herramientas de IA

Proyecto individual. Se deja constancia del uso asistido de inteligencia artificial durante el desarrollo del proyecto.

- **Herramientas:** Gemini (Google) para la versión inicial `v1.0.0`; Claude (Anthropic) para la revisión `v1.1.0`.
- **Autorización del docente:** [PENDIENTE: indicar fecha o medio en que el docente autorizó el uso de IA].
- **Responsabilidad:** el autor revisó, ejecutó y es responsable de todo el código y la documentación incorporados.

### Distribución del trabajo

| Contribución propia (Carlos Eduardo Vanegas Gutiérrez) | Apoyo de IA |
| :--- | :--- |
| Definición de la arquitectura y decisión del ADR (modelo híbrido ficha + bitácora, réplicas sin estado, Compose en lugar de Kubernetes) | Generación del código de la API, el esquema SQL, la interfaz y los scripts a partir de esas definiciones |
| Requisitos funcionales y no funcionales a partir de la ficha del proyecto | Borradores de redacción de la documentación |
| Diseño de las pruebas: casos, datos de entrada, resultados esperados y objetivo de escalamiento | Generación del código de las pruebas y del script de carga |
| Revisión, ejecución y correcciones (por ejemplo, la consulta histórica con `reporte_vinculado` y la configuración de `pytest`) | Señalamiento de hallazgos durante la revisión |
| Despliegue y operación en el sandbox de AWS Academy | — |


| Tarea asistida | Revisión realizada por el equipo | Prueba de verificación aplicada |
| :--- | :--- | :--- |
| Estructura inicial del esquema SQL (`migrations/001_init.sql`) y restricciones de idempotencia | Revisión manual de llaves foráneas, tipos `TIMESTAMP` e índice único parcial `uq_bitacora_cierre_unico`. | Ejecución en PostgreSQL 16 y prueba de cierre repetido (`PI-01`). |
| Borrador de endpoints FastAPI y lógica de dominio (`domain.py`, `main.py`) | Verificación de consultas parametrizadas, bloqueos `FOR UPDATE` y reglas exactas de la ficha (`90 min` / `150 min`). | Ejecución de `pytest` (unitarias, integración y contrato) y script `test_ficha_curl.sh`. |
| Revisión de la versión 1.1.0 con Claude (Anthropic): corrección de `pytest.ini`, ajuste de la consulta histórica con `reporte_vinculado`, trazas `X-Request-ID`, `/metricas`, script `ops.sh`, CI con SBOM y guía de despliegue por SSH | Lectura de cada cambio (`git diff`) y contraste con la ficha y el procedimiento LibreReserva del curso. | `pytest` 12/12 aprobadas, `test_ficha_curl.sh` con todas las verificaciones en OK, `ruff` sin hallazgos. |
| Plantilla de scripts de carga y respaldo (`prueba_escala.py`, `backup_restore_verify.sh`) | Validación de parámetros de AWS Academy (`gp2`, `t3.small`, `LabInstanceProfile`) y puertos locales. | Ejecución directa en el sandbox de AWS Academy y verificación `diff -u` con código `0`. |

**Protección de información y licencias:** No se compartieron credenciales reales, datos personales ni secretos institucionales. Todas las reservas y usuarios utilizados son ficticios. Las dependencias empleadas (`FastAPI`, `PostgreSQL`, `Caddy`, `pytest`) cuentan con licencias permisivas de código abierto (MIT / PostgreSQL / Apache 2.0).
