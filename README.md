# Mantenimiento de Laboratorios Universitarios

**Proyecto final · Informática I · Especialización en Ingeniería de Software**
**Universidad Distrital Francisco José de Caldas · Grupo 4**
**Autor (proyecto individual):** Carlos Eduardo Vanegas Gutiérrez (`cevanegasg@udistrital.edu.co`)

| Versión presentada | Commit | Región |
| :--- | :--- | :--- |
| `v1.1.0` | [PENDIENTE: SHA de `git rev-parse --short HEAD` en la EC2] | `us-east-1` (verificar en el README del sandbox) |

El docente reporta fallas, la coordinación asigna órdenes y consulta qué equipos están disponibles en un laboratorio a una fecha y hora (actual o pasada), y el técnico registra el inicio y el cierre de la reparación. El historial distingue el **tiempo de reparación** (cierre − inicio del trabajo técnico) del **tiempo total fuera de servicio** (cierre − reporte). El mismo identificador de orden se usa en el reporte, la asignación, la reparación y el cierre.

---

## Documentación y evidencias

| Documento | Contenido | RA |
| :--- | :--- | :--- |
| [ADR-001 · Arquitectura y estado de equipos](docs/adr/ADR-001-arquitectura-y-estado-equipos.md) | Usuarios, restricciones, alternativas comparadas, decisión por costo y prueba, C4 de contexto y contenedores, secuencias UML | RA1–RA4 |
| [Requisitos](docs/requisitos.md) | Requisitos funcionales y no funcionales | RA1 |
| [Plan y matriz de pruebas](docs/plan-pruebas.md) | Casos por requisito, datos, esperado vs. obtenido, escalamiento | RA5 |
| [Uso de IA](docs/uso-ia.md) | Herramientas, tareas, revisión y verificación | RA6 |
| [Operación, seguridad y escalamiento](docs/evidencias/escalamiento-y-operacion.md) | SLO, traza, fallo controlado, respaldo, amenaza y control, SBOM | RA8–RA9 |
| [Guía de despliegue en el sandbox por SSH](docs/GUIA-SANDBOX-SSH.md) | Paso a paso desde Windows sin git local | RA7, RA10 |
| [Herramientas: MobaXterm, Navicat y PyCharm](docs/GUIA-HERRAMIENTAS-WINDOWS.md) | Sesión y túneles SSH, conexión a la base, proyecto y pruebas en el IDE | RA7, RA10 |

---

## Arquitectura y tecnologías

```
Navegador ──túnel SSH──▶ Caddy :8080 (loopback EC2) ──▶ api_a / api_b (FastAPI) ──▶ PostgreSQL 16 (volumen pgdata)
```

| Componente | Tecnología | Por qué |
| :--- | :--- | :--- |
| API REST | Python 3.12, FastAPI, Uvicorn | Contrato OpenAPI automático (`/docs`), validación con Pydantic; tecnología sugerida en el enunciado |
| Base de datos | PostgreSQL 16 | Transacciones ACID, `SELECT … FOR UPDATE` para asignaciones simultáneas e índice único parcial para el cierre idempotente |
| Interfaz | HTML + JavaScript servido por Caddy | Vistas para docente, coordinación y técnico sin otro servidor |
| Proxy y balanceo | Caddy 2 | Round-robin con verificación de salud y `X-Request-ID` por solicitud |
| Despliegue | Docker Compose en una EC2 | Misma configuración de referencia que LibreReserva; se reproduce desde un clon limpio |

**¿Kubernetes?** No. La carga de un laboratorio y el presupuesto del sandbox (una `t3.small`, 2 vCPU y 2 GiB) no justifican un plano de control: Compose ya permite dos réplicas balanceadas, reinicio automático y secretos por archivo de entorno. La prueba de escalamiento mide si una segunda réplica es necesaria; si la carga requiriera varias máquinas o autoescalado, entonces sí se evaluaría un orquestador.

---

## Requisitos en AWS Academy

| Recurso | Valor |
| :--- | :--- |
| Instancia | EC2 `t3.small` (2 vCPU, 2 GiB), Ubuntu Server 24.04 LTS x86-64 |
| Disco | EBS `gp3` de 20 GiB (3000 IOPS), eliminación al terminar activada |
| Perfil IAM | `LabInstanceProfile` (habilita también Session Manager) |
| Par de claves | `vockey` (archivo `labsuser.pem` de *AWS Details*) |
| Grupo de seguridad | Entrada solo TCP 22 desde la IP del equipo; 8080 y 5432 solo en loopback de la EC2 (túnel SSH) |
| Consumo medido | [PENDIENTE: salida de `./scripts/ops.sh estado`] (referencia: PostgreSQL ~120 MB, cada API ~80 MB, Caddy ~30 MB) |

---

## Inicio desde un clon limpio

Todos los comandos se ejecutan en la EC2, desde la raíz del clon. El paso a paso completo, incluida la conexión por SSH desde Windows, está en [docs/GUIA-SANDBOX-SSH.md](docs/GUIA-SANDBOX-SSH.md).

```bash
git clone https://github.com/cevanegas/mantenimiento-laboratorios-udistrital.git
cd mantenimiento-laboratorios-udistrital
git checkout v1.1.0            # versión presentada
./scripts/ops.sh preparar      # Docker, Compose, git, jq (solo la primera vez; luego salir y volver a entrar)
./scripts/ops.sh env           # crea deploy/.env con contraseña aleatoria (fuera de Git)
./scripts/ops.sh up 1          # construye y levanta 1 réplica (usar "up 2" para 2 réplicas)
./scripts/ops.sh migrar        # esquema
./scripts/ops.sh datos         # 3 equipos de la ficha (Lab-Redes-1) + 40 para la prueba de carga (Lab-Carga)
```

## Acceso a la interfaz

Desde el portátil, con el túnel SSH abierto (`ssh -L 8080:127.0.0.1:8080 …`, ver la guía):

- Interfaz: <http://127.0.0.1:8080/>
- Contrato OpenAPI / Swagger: <http://127.0.0.1:8080/docs>
- Salud y versión: <http://127.0.0.1:8080/salud> · Métricas: <http://127.0.0.1:8080/metricas>
- Ficha vs. historial: <http://127.0.0.1:8080/api/v1/laboratorios/Lab-Redes-1/consistencia>
- Base de datos (Navicat): túnel SSH a `127.0.0.1:5432` de la EC2; consultas de apoyo en `scripts/sql/consultas-demo.sql`

## Pruebas

```bash
./scripts/ops.sh pruebas    # unitarias, contrato e integración; informe con el SHA en dist/pruebas/
./scripts/ops.sh ficha      # caso de la ficha por HTTP con verificaciones OK/FALLA
./scripts/ops.sh escala     # técnicos actualizando órdenes + coordinación consultando; 1 vs. 2 réplicas
./scripts/ops.sh fallo      # fallo controlado de PostgreSQL y recuperación
./scripts/ops.sh respaldo   # pg_dump → pg_restore en base separada → diff
./scripts/ops.sh traza <id> # sigue una solicitud por su X-Request-ID
```

El flujo de GitHub Actions (`.github/workflows/ci.yml`) repite en cada push el análisis estático, la auditoría de dependencias, las pruebas con PostgreSQL, la construcción de la imagen y el SBOM.

## Retiro de recursos

```bash
./scripts/ops.sh down       # elimina contenedores, red y volumen
```

Luego, en la consola: **EC2 → Instancias → Terminar instancia**, comprobar en **EC2 → Volúmenes** que el disco se eliminó, borrar el grupo de seguridad `mant-labs-ssh` y revocar el token de GitHub usado para clonar.

## Credenciales

Ninguna credencial está en el repositorio. `deploy/.env` se genera en la EC2 y está en `.gitignore`; `deploy/.env.example` solo tiene valores ficticios. El token de GitHub se usa una vez al clonar y no se guarda en disco.
