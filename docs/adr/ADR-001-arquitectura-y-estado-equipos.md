# ADR-001: Estrategia de registro del estado de equipos y arquitectura del sistema

- **Estado:** Aceptado
- **Fecha:** 2026-12-02 (revisado 2026-12-04, versión 1.1.0)
- **Autor:** Carlos Eduardo Vanegas Gutiérrez (Grupo 4)

## 1. Contexto y usuarios

El sistema atiende a tres perfiles en laboratorios universitarios:
1. **Docentes:** Reportan fallas de equipos durante o antes de prácticas.
2. **Coordinación de laboratorios:** Asigna técnicos, prioriza órdenes pendientes y consulta qué equipos están disponibles en una fecha y hora determinadas (presente o pasado).
3. **Técnicos de mantenimiento:** Registran el inicio de la reparación y el cierre con el trabajo realizado.

**Restricciones:**
- Presupuesto limitado al sandbox de AWS Academy (`t3.small`, 2 vCPU, 2 GiB RAM, EBS `gp3` de 20 GiB).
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

Se adopta la **Alternativa C: Modelo Híbrido Transaccional**:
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

### 4.4 Diagrama de Secuencia UML - Consulta de coordinación (operación evaluada en la prueba de escalamiento)

```mermaid
sequenceDiagram
  actor Coord as Coordinación
  participant Caddy
  participant API as FastAPI (api_a / api_b)
  participant PG as PostgreSQL

  Coord->>Caddy: GET /api/v1/laboratorios/Lab-Redes-1/disponibilidad?fecha_hora=09:30
  Caddy->>API: Reenvía con X-Request-ID (round-robin)
  API->>PG: SELECT equipos WHERE laboratorio = $1
  loop por cada equipo
    API->>PG: último evento de bitacora_ordenes con fecha_hora <= $2 (índice equipo_id, fecha_hora)
  end
  API->>PG: órdenes abiertas a esa hora + MTTR (solo reparaciones cerradas)
  API-->>Caddy: 200 OK {disponibles: 2, en_reparacion: 1, pendientes por prioridad}
  Caddy-->>Coord: 200 OK + X-Request-ID + X-Replica
```

---

## 5. Justificación por costo y por resultado de la prueba

| Criterio | Alternativa A (solo ficha) | Alternativa C (adoptada) |
| :--- | :--- | :--- |
| Costo de infraestructura | 1 `t3.small` | 1 `t3.small` (igual: no requiere servicios adicionales) |
| Costo de la consulta actual | 1 lectura por equipo | 1 lectura por equipo (misma ficha) |
| Costo de la consulta histórica | No es posible | 1 búsqueda indexada por equipo en la bitácora |
| Costo de escritura | 1 `UPDATE` | 1 `UPDATE` + 1 `INSERT` en la misma transacción |
| Resultado del caso de la ficha | Falla: a las 09:30 consultado después de las 10:30 devuelve 3 disponibles | Cumple: 2 disponibles / 1 en reparación a las 09:30; 90 / 150 min; 1 cierre |

El sobrecosto de la alternativa C es una inserción adicional por cambio de estado, que es despreciable para la carga de un laboratorio y se compensa con la consulta histórica exacta exigida por la ficha. La prueba de escalamiento (ver [`docs/evidencias/escalamiento-y-operacion.md`](../evidencias/escalamiento-y-operacion.md)) se contrasta contra el objetivo `p95 ≤ 300 ms` y `errores < 1 %`.

**Ajuste derivado de las pruebas (v1.1.0):** un segundo reporte (`reporte_vinculado`) sobre un equipo que ya estaba en reparación hacía que la consulta histórica lo mostrara como `falla_reportada`. La reconstrucción ahora ignora ese tipo de evento, porque no cambia el estado del equipo. Prueba: `test_reporte_vinculado_no_altera_estado_en_reparacion`.

## 6. Responsabilidad sobre los datos y consistencia

| Dato | Componente que lo escribe | Consistencia requerida |
| :--- | :--- | :--- |
| `ordenes` (estado, técnico, horas) | API, endpoints `asignar`, `iniciar`, `cerrar` | **Inmediata**: decide transiciones válidas; se lee con `FOR UPDATE` |
| `bitacora_ordenes` (eventos inmutables) | API, en la misma transacción del cambio de estado | **Inmediata**: garantiza un único cierre (índice único parcial) |
| `equipos.estado_actual` (ficha) | API, en la misma transacción | **Inmediata** para la disponibilidad actual |
| Consulta histórica y MTTR | Solo lectura | **Admite demora**: podría servirse desde una réplica de lectura o una caché con TTL corto sin afectar las reglas |

## 7. Comunicación entre módulos

- Interfaz → Caddy → API: HTTP/JSON síncrono. El contrato se publica en OpenAPI (`/openapi.json`) y se verifica con pruebas de contrato.
- API → PostgreSQL: conexión `psycopg` con consultas parametrizadas; la transacción es el mecanismo de coordinación entre réplicas (estado compartido en la base, réplicas sin estado).
- **Caché, mensajería y gRPC no se usan**: con un solo dominio, tres perfiles de usuario y una base única, una cola o gRPC agregarían componentes sin resolver un problema medido. Se reconsiderarían si la prueba mostrara saturación de lecturas (caché) o si se integraran notificaciones a técnicos (mensajería).

## 8. Consecuencias

- (+) Una sola fuente de verdad transaccional; las réplicas de la API pueden crecer horizontalmente sin estado.
- (+) Consulta histórica exacta y auditoría completa por orden.
- (−) PostgreSQL es punto único de falla en el sandbox; se mitiga con volumen persistente y respaldo/restauración verificados (`scripts/ops.sh respaldo`).
- (−) La consulta histórica hace una búsqueda por equipo; con laboratorios de cientos de equipos convendría una única consulta con `DISTINCT ON`.
