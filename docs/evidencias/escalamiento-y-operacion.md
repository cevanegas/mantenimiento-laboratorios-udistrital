# Evidencias de Operación, Seguridad y Escalamiento (RA8 y RA9)

## 1. Indicador de servicio (SLI / SLO)
- **SLI:** Porcentaje de respuestas exitosas (`HTTP 2xx`) en `/api/v1/laboratorios/{lab}/disponibilidad` y latencia `p95`.
- **SLO interno:** Disponibilidad mensual >= 99.5%, latencia `p95 <= 300 ms` bajo carga normal.

## 2. Fallo controlado y recuperación
1. Con el servicio activo, ejecutar `docker compose -f deploy/docker-compose.yml stop postgres`.
2. Consultar `GET /salud`: la API responde `503 Service Unavailable` y registra el error de conexión en los logs (`docker logs mant-api-a --tail=20`).
3. Restaurar el servicio con `docker compose -f deploy/docker-compose.yml start postgres`.
4. Verificar `GET /salud` (`200 OK`) y confirmar que los registros de `ordenes` y `bitacora_ordenes` persisten intactos en el volumen `pgdata`.

## 3. Seguridad y control de amenazas (RA9)
- **Amenaza documentada:** Inyección SQL en el parámetro `{laboratorio}` o en los campos de texto libre (`tipo_falla`, `trabajo_realizado`).
- **Control aplicado:** Uso estricto de consultas parametrizadas (`%s` en `psycopg`) y validación de esquemas con `Pydantic` (`pattern` en prioridades y longitudes máximas).
- **Prueba del control:** Enviar `Lab-Redes-1' OR '1'='1` en `GET /api/v1/laboratorios/.../disponibilidad` devuelve `404 Not Found` sin exponer datos ni alterar la consulta.
- **Inventario de componentes (SBOM):** Dependencias fijadas con versión exacta en `api/requirements.txt` (`fastapi==0.115.6`, `uvicorn==0.32.1`, `psycopg==3.2.3`, `pydantic==2.10.3`).
