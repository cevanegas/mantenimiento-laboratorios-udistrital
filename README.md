# Mantenimiento de Laboratorios Universitarios

**Proyecto Final - Informática I (Especialización en Ingeniería de Software)**  
**Universidad Distrital Francisco José de Caldas**  
**Grupo 4:** Carlos Eduardo Vanegas Gutiérrez (`cevanegasg@udistrital.edu.co`) · Santiago Sánchez Moya (`sansanchezm@udistrital.edu.co`)  
**Versión:** `v1.0.0`

Aplicación web y API REST para la gestión de mantenimiento de equipos en laboratorios universitarios. Permite a docentes reportar fallas, a la coordinación asignar órdenes y consultar la disponibilidad de equipos en cualquier instante (actual o pasado), y a los técnicos registrar el inicio y cierre de reparaciones diferenciando el tiempo de reparación del tiempo total fuera de servicio.

---

## Enlaces de documentación y evidencias

- **Documento de Arquitectura y ADR (C4 + Secuencia UML):** [`docs/adr/ADR-001-arquitectura-y-estado-equipos.md`](docs/adr/ADR-001-arquitectura-y-estado-equipos.md)
- **Requisitos funcionales y no funcionales:** [`docs/requisitos.md`](docs/requisitos.md)
- **Plan y matriz de pruebas (RA5):** [`docs/plan-pruebas.md`](docs/plan-pruebas.md)
- **Registro de uso de IA (RA6):** [`docs/uso-ia.md`](docs/uso-ia.md)
- **Evidencias de escalamiento y operación (RA8/RA9):** [`docs/evidencias/escalamiento-y-operacion.md`](docs/evidencias/escalamiento-y-operacion.md)

---

## Arquitectura y tecnologías

- **API REST:** Python 3.12 + FastAPI + Uvicorn (contrato OpenAPI automático en `/docs` y `/openapi.json`, validación con Pydantic).
- **Base de datos:** PostgreSQL 16 con volumen persistente (`pgdata`), consultas parametrizadas (`psycopg`) e índice único parcial para garantizar idempotencia en el cierre de órdenes.
- **Interfaz Web:** HTML5 + CSS + JavaScript servido desde el proxy inverso, con vistas separadas para Docente, Coordinación y Técnico.
- **Balanceador / Proxy inverso:** Caddy 2 (round-robin entre `api_a` y `api_b` en modo escalado).
- **Despliegue:** Docker Compose sobre una instancia EC2 (`t3.small`, Ubuntu 24.04 LTS, EBS `gp2` de 20 GiB) en **AWS Academy Learner Lab**.
- **¿Por qué Docker Compose y no Kubernetes?** Para la carga de un laboratorio universitario y el presupuesto del sandbox de AWS Academy (una instancia `t3.small` con 2 vCPU y 2 GiB RAM), Kubernetes introduce una sobrecarga de plano de control innecesaria. Docker Compose permite escalar réplicas detrás de Caddy, gestionar secretos por variables de entorno y reproducir el entorno desde un clon limpio en menos de 2 minutos.

---

## Requisitos de despliegue en AWS Academy

- **Región:** `us-east-1` (N. Virginia).
- **Instancia EC2:** `t3.small` (2 vCPU, 2 GiB RAM), AMI Ubuntu Server 24.04 LTS (x86-64).
- **Almacenamiento:** Volumen raíz EBS `gp2` de 20 GiB, sin cifrado, con eliminación al terminar activada.
- **Permisos IAM:** Perfil de instancia `LabInstanceProfile` (habilita acceso por AWS Systems Manager Session Manager sin abrir puerto SSH).
- **Consumo estimado de recursos:** PostgreSQL (~120 MB RAM), 2 réplicas FastAPI (~160 MB RAM en total), Caddy (~30 MB RAM). Total aproximado: ~310 MB RAM y <15% CPU en reposo.

---

## Procedimiento de inicio desde un clon limpio

### 1. Preparar la instancia EC2 (via Session Manager)

```bash
sudo su - ubuntu
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 git curl jq python3-pip
sudo usermod -aG docker ubuntu
newgrp docker
```

### 2. Clonar el repositorio y configurar variables (sin secretos en Git)

```bash
git clone <URL_DE_TU_REPOSITORIO> mantenimiento-laboratorios
cd mantenimiento-laboratorios
cp deploy/.env.example deploy/.env
# Editar deploy/.env si se desea cambiar la contraseña local de PostgreSQL
```

### 3. Levantar servicios (modo 1 réplica o modo 2 réplicas)

**Modo base (1 réplica):**
```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

**Modo escalado (2 réplicas detrás de Caddy):**
```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.scale.yml --env-file deploy/.env up -d --build
```

### 4. Cargar migraciones y datos de prueba (3 equipos disponibles)

```bash
docker exec -i mant-postgres psql -U curso -d mantenimiento < migrations/001_init.sql
docker exec -i mant-postgres psql -U curso -d mantenimiento < migrations/002_seed.sql
```

### 5. Acceso a la interfaz y documentación API

- **Interfaz Web (via túnel SSM o localhost en EC2):** `http://127.0.0.1:8080/`
- **Swagger / OpenAPI:** `http://127.0.0.1:8080/docs`
- **Verificación de salud:** `curl -s http://127.0.0.1:8080/salud | jq`

---

## Ejecución de pruebas

### Pruebas unitarias, integración y contrato (pytest)

```bash
# Ejecutar unitarias dentro del contenedor de la API
docker exec mant-api-a pytest -v tests/unit

# Ejecutar pruebas de integración y contrato contra PostgreSQL
docker exec mant-api-a pytest -v tests/integration tests/contract
```

### Validación de la ficha por curl

```bash
chmod +x scripts/test_ficha_curl.sh
./scripts/test_ficha_curl.sh
```

### Prueba de escalamiento (4 ejecuciones: 1 vs 2 réplicas)

```bash
chmod +x loadtest/run_scale_suite.sh
./loadtest/run_scale_suite.sh
```

### Respaldo, restauración y comprobación de integridad (pg_dump / pg_restore)

```bash
chmod +x scripts/backup_restore_verify.sh
./scripts/backup_restore_verify.sh
```

---

## Retiro de recursos al finalizar

1. Detener y eliminar contenedores y volúmenes en la instancia EC2:
   ```bash
   docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.scale.yml --env-file deploy/.env down -v
   ```
2. En la consola de AWS Academy (EC2 → Instancias): seleccionar la instancia `t3.small` → **Estado de la instancia** → **Terminar instancia**.
3. Verificar en **EC2 → Volúmenes** que el volumen `gp2` de 20 GiB haya sido eliminado.
