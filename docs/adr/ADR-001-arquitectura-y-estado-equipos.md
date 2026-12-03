# ADR-001: Estrategia de registro del estado de equipos y arquitectura del sistema

- **Estado:** Aceptado
- **Fecha:** 2026-12-02
- **Autores:** Carlos Eduardo Vanegas Gutiérrez, Santiago Sánchez Moya (Grupo 4)

## 1. Contexto y usuarios

El sistema atiende a tres perfiles en laboratorios universitarios:
1. **Docentes:** Reportan fallas de equipos durante o antes de prácticas.
2. **Coordinación de laboratorios:** Asigna técnicos, prioriza órdenes pendientes y consulta qué equipos están disponibles en una fecha y hora determinadas (presente o pasado).
3. **Técnicos de mantenimiento:** Registran el inicio de la reparación y el cierre con el trabajo realizado.

**Restricciones:**
- Presupuesto limitado al sandbox de AWS Academy (`t3.small`, 2 vCPU, 2 GiB RAM, EBS `gp2` de 20 GiB).
- Se debe distinguir el tiempo total fuera de servicio del tiempo efectivo de reparación.
- Se deben soportar consultas históricas (ej. estado a las 09:30 tras haber cerrado a las 10:30), asignaciones simultáneas y cierres repetidos sin duplicar anotaciones.

---

## 2. Alternativas evaluadas para el estado del equipo

| Criterio | Alternativa A: Solo estado en ficha (`equipos.estado_actual`) | Alternativa B: Solo cálculo desde `bitacora_ordenes` | Alternativa C (Adoptada): Modelo híbrido (Ficha + Bitácora inmutable) |
| :--- | :--- | :--- | :--- |
| **Costo de consulta actual** | Muy bajo (`O(1)` por fila). | Medio/Alto (requiere agrupar o buscar último evento por equipo). | Muy bajo para estado actual; indexado `(equipo_id, fecha_hora)` para consultas históricas. |
| **Consulta a fecha pasada** | **No soportada** (sobrescribe el historial). | Soportada con exactitud. | Soportada con exactitud reconstruyendo desde `bitacora_ordenes`. |
| **Riesgo de discrepancias** | Alto si no hay auditoría. | Nulo (fuente única). | Controlado: ambos se actualizan en la **misma transacción ACID** en PostgreSQL. |
| **Consistencia ante concurrencia** | Vulnerable sin bloqueos. | Segura si es append-only. | `SELECT ... FOR UPDATE` en asignaciones e índice único parcial `uq_bitacora_cierre_unico` para idempotencia de cierre. |

## 3. Decisión adoptada

Se adopta la **Alternativa C (Modelo Híbrido Transaccional)**:
- **Escritura atómica:** Cada cambio de estado actualiza `ordenes`, actualiza `equipos.estado_actual` e inserta un evento inmutable en `bitacora_ordenes` dentro de una única transacción en PostgreSQL.
- **Asignación simultánea:** Dos coordinadores intentando asignar la misma orden ejecutan `SELECT ... FOR UPDATE` sobre la fila de la orden. El primero realiza la transición `abierta -> asignada`; el segundo recibe `409 Conflict` porque el estado ya cambió.
- **Cierre repetido (Idempotencia):** Si un técnico o la red reenvía `PATCH /ordenes/{id}/cerrar`, la API detecta que el estado ya es `cerrada` y responde `200 OK` con `procesado: false`. Como segunda línea de defensa, el índice `uq_bitacora_cierre_unico` en PostgreSQL impide físicamente dos cierres para el mismo `orden_id`.

---

## 4. Diagramas de Arquitectura

### 4.1 Diagrama C4 - Contexto

```mermaid
C4Context
  title Contexto - Mantenimiento de Laboratorios Universitarios
  Person(docente, "Docente", "Reporta fallas de equipos en laboratorio")
  Person(coord, "Coordinación", "Asigna técnicos y consulta disponibilidad y MTTR")
  Person(tecnico, "Técnico", "Inicia y cierra reparaciones")
  System(sistema, "Sistema de Mantenimiento de Laboratorios", "Gestiona órdenes de trabajo, bitácora y disponibilidad de equipos")

  Rel(docente, sistema, "Reporta fallas (HTTPS/HTTP)")
  Rel(coord, sistema, "Asigna órdenes y consulta tablero")
  Rel(tecnico, sistema, "Registra inicio y cierre de reparaciones")
```

### 4.2 Diagrama C4 - Contenedores (Despliegue en EC2)

```mermaid
C4Container
  title Contenedores - Despliegue Docker Compose en AWS EC2 (t3.small)
  Person(usuario, "Docente / Coordinación / Técnico", "Accede vía navegador o API")

  Container_Boundary(ec2, "Instancia AWS EC2 (Ubuntu 24.04 - t3.small)") {
    Container(caddy, "Caddy Proxy Inverso", "Caddy 2", "Sirve interfaz estática y balancea tráfico round-robin")
    Container(api_a, "API Réplica A", "Python / FastAPI", "Reglas de negocio, validaciones y contrato REST")
    Container(api_b, "API Réplica B", "Python / FastAPI", "Segunda réplica para escalamiento horizontal")
    ContainerDb(pg, "PostgreSQL 16", "PostgreSQL + Volumen EBS gp2", "Persistencia ACID de equipos, órdenes y bitácora")
  }

  Rel(usuario, caddy, "HTTP :8080")
  Rel(caddy, api_a, "HTTP :8000")
  Rel(caddy, api_b, "HTTP :8000")
  Rel(api_a, pg, "TCP :5432 (psycopg)")
  Rel(api_b, pg, "TCP :5432 (psycopg)")
```

### 4.3 Diagrama de Secuencia UML - Cierre de orden y reenvío idempotente

```mermaid
sequenceDiagram
  actor Tecnico
  participant Caddy
  participant API as FastAPI (api_a / api_b)
  participant PG as PostgreSQL

  Tecnico->>Caddy: PATCH /api/v1/ordenes/1/cerrar (10:30)
  Caddy->>API: Reenvía solicitud
  API->>PG: BEGIN + SELECT * FROM ordenes WHERE id=1 FOR UPDATE
  PG-->>API: orden (estado='en_reparacion')
  API->>PG: INSERT INTO bitacora_ordenes (estado='cerrada')
  API->>PG: UPDATE ordenes SET estado='cerrada', hora_cierre='10:30'
  API->>PG: UPDATE equipos SET estado_actual='disponible'
  API->>PG: COMMIT
  API-->>Tecnico: 200 OK (procesado=true, rep=90m, fuera=150m)

  Note over Tecnico,PG: Reenvío duplicado del mismo cierre
  Tecnico->>Caddy: PATCH /api/v1/ordenes/1/cerrar (10:30)
  Caddy->>API: Reenvía solicitud
  API->>PG: SELECT * FROM ordenes WHERE id=1 FOR UPDATE
  PG-->>API: orden (estado='cerrada')
  API-->>Tecnico: 200 OK (procesado=false, sin duplicar bitácora)
```
