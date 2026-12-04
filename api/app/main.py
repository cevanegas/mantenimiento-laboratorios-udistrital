import os
import json
import time
import uuid
import logging
import threading
from collections import defaultdict
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import psycopg

from app.database import get_connection
from app.domain import (
    validar_transicion,
    calcular_tiempos_orden,
    calcular_mttr,
    MAPEO_ESTADO_EQUIPO,
    PRIORIDAD_PESO,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
)
REPLICA_ID = os.getenv("REPLICA_ID", "api-local")
APP_VERSION = os.getenv("APP_VERSION", "dev")
logger = logging.getLogger(REPLICA_ID)
access_logger = logging.getLogger("acceso")

app = FastAPI(
    title="API Mantenimiento de Laboratorios Universitarios",
    version="1.1.0",
    description="Gestión de reportes de fallas, órdenes de trabajo, bitácora y disponibilidad de equipos.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Observabilidad: traza por solicitud y métricas en memoria (por réplica) ---
_metricas_lock = threading.Lock()
_metricas = {
    "inicio": datetime.now().isoformat(timespec="seconds"),
    "solicitudes_total": 0,
    "errores_5xx": 0,
    "por_ruta": defaultdict(lambda: {"total": 0, "errores_5xx": 0, "latencia_ms_acumulada": 0.0}),
}


@app.middleware("http")
async def trazar_solicitud(request: Request, call_next):
    """Propaga X-Request-ID (lo genera Caddy o el cliente) y registra una línea JSON
    por solicitud: permite seguir una petición desde el balanceador hasta la réplica."""
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    t0 = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Replica"] = REPLICA_ID
        return response
    finally:
        dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        route = request.scope.get("route")
        plantilla = getattr(route, "path", request.url.path)
        with _metricas_lock:
            _metricas["solicitudes_total"] += 1
            r = _metricas["por_ruta"][f"{request.method} {plantilla}"]
            r["total"] += 1
            r["latencia_ms_acumulada"] += dur_ms
            if status >= 500:
                _metricas["errores_5xx"] += 1
                r["errores_5xx"] += 1
        access_logger.info(json.dumps({
            "evento": "solicitud",
            "request_id": request_id,
            "replica": REPLICA_ID,
            "metodo": request.method,
            "ruta": request.url.path,
            "estado_http": status,
            "duracion_ms": dur_ms,
        }, ensure_ascii=False))


@app.get("/metricas")
def metricas():
    with _metricas_lock:
        por_ruta = {
            k: {
                "total": v["total"],
                "errores_5xx": v["errores_5xx"],
                "latencia_media_ms": round(v["latencia_ms_acumulada"] / v["total"], 2) if v["total"] else 0.0,
            }
            for k, v in _metricas["por_ruta"].items()
        }
        return {
            "replica": REPLICA_ID,
            "version": APP_VERSION,
            "desde": _metricas["inicio"],
            "solicitudes_total": _metricas["solicitudes_total"],
            "errores_5xx": _metricas["errores_5xx"],
            "por_ruta": por_ruta,
        }


# --- Modelos Pydantic ---
class ReporteFallaIn(BaseModel):
    equipo_id: int
    tipo_falla: str = Field(..., min_length=3, max_length=120)
    prioridad: str = Field(..., pattern="^(baja|media|alta|critica)$")
    responsable: str = Field(..., min_length=2, max_length=80)
    fecha_hora: Optional[datetime] = None


class AsignarOrdenIn(BaseModel):
    tecnico: str = Field(..., min_length=2, max_length=80)
    responsable: str = Field(..., min_length=2, max_length=80)
    fecha_hora: Optional[datetime] = None


class IniciarReparacionIn(BaseModel):
    responsable: str = Field(..., min_length=2, max_length=80)
    fecha_hora: Optional[datetime] = None


class CerrarOrdenIn(BaseModel):
    responsable: str = Field(..., min_length=2, max_length=80)
    trabajo_realizado: str = Field(..., min_length=3)
    fecha_hora: Optional[datetime] = None


# --- Endpoints de Salud ---
@app.get("/salud")
def salud():
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return {"estado": "ok", "db": "conectada", "replica": REPLICA_ID, "version": APP_VERSION}
    except Exception as exc:
        logger.error("Fallo de conexión a PostgreSQL: %s", exc)
        raise HTTPException(status_code=503, detail="Base de datos no disponible") from exc


# --- Equipos ---
@app.get("/api/v1/equipos")
def listar_equipos():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM equipos ORDER BY id")
            return {"replica": REPLICA_ID, "equipos": cur.fetchall()}


# --- Validaciones de coherencia temporal ---
def _fmt(ts):
    return ts.strftime("%Y-%m-%d %H:%M")


def _validar_no_anterior_orden(cur, orden_id: int, ts: datetime):
    """Un cambio de estado no puede registrarse con una hora anterior al último cambio de la orden."""
    cur.execute(
        "SELECT max(fecha_hora) AS ultima FROM bitacora_ordenes WHERE orden_id = %s AND estado <> 'reporte_vinculado'",
        (orden_id,),
    )
    ultima = cur.fetchone()["ultima"]
    if ultima is not None and ts < ultima:
        raise HTTPException(
            status_code=422,
            detail=f"La hora indicada ({_fmt(ts)}) es anterior al último cambio de la orden ({_fmt(ultima)}).",
        )


def _validar_no_anterior_equipo(cur, equipo_id: int, ts: datetime):
    """Un reporte no puede quedar antes del último evento registrado para el equipo."""
    cur.execute(
        "SELECT max(fecha_hora) AS ultima FROM bitacora_ordenes WHERE equipo_id = %s",
        (equipo_id,),
    )
    ultima = cur.fetchone()["ultima"]
    if ultima is not None and ts < ultima:
        raise HTTPException(
            status_code=422,
            detail=f"La hora del reporte ({_fmt(ts)}) es anterior al último evento del equipo ({_fmt(ultima)}). "
                   "Use una hora posterior o reinicie los datos de demostración.",
        )


# --- Listados para el tablero ---
@app.get("/api/v1/laboratorios")
def listar_laboratorios():
    """Resumen actual por laboratorio: equipos por estado y órdenes pendientes."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.laboratorio, min(e.sede) AS sede, count(*) AS total,
                       count(*) FILTER (WHERE e.estado_actual = 'disponible') AS disponibles,
                       count(*) FILTER (WHERE e.estado_actual = 'falla_reportada') AS falla_reportada,
                       count(*) FILTER (WHERE e.estado_actual = 'en_reparacion') AS en_reparacion,
                       (SELECT count(*) FROM ordenes o JOIN equipos e2 ON e2.id = o.equipo_id
                         WHERE e2.laboratorio = e.laboratorio AND o.estado <> 'cerrada') AS ordenes_pendientes
                FROM equipos e
                GROUP BY e.laboratorio
                ORDER BY e.laboratorio
                """
            )
            return {"laboratorios": cur.fetchall(), "replica": REPLICA_ID}


@app.get("/api/v1/ordenes")
def listar_ordenes(
    laboratorio: Optional[str] = None,
    estado: Optional[str] = Query(default=None, pattern="^(abierta|asignada|en_reparacion|cerrada)$"),
    limite: int = Query(default=100, ge=1, le=500),
):
    """Órdenes (pendientes primero, por prioridad) con sus tiempos y reportes vinculados."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT o.*, e.codigo AS equipo_codigo, e.nombre AS equipo_nombre, e.laboratorio, e.sede,
                       (SELECT count(*) FROM bitacora_ordenes b
                         WHERE b.orden_id = o.id AND b.estado = 'reporte_vinculado') AS reportes_vinculados
                FROM ordenes o
                JOIN equipos e ON e.id = o.equipo_id
                WHERE (%(lab)s::text IS NULL OR e.laboratorio = %(lab)s)
                  AND (%(est)s::text IS NULL OR o.estado = %(est)s)
                ORDER BY CASE WHEN o.estado = 'cerrada' THEN 1 ELSE 0 END,
                         CASE o.prioridad WHEN 'critica' THEN 1 WHEN 'alta' THEN 2 WHEN 'media' THEN 3 ELSE 4 END,
                         o.hora_reporte DESC
                LIMIT %(lim)s
                """,
                {"lab": laboratorio, "est": estado, "lim": limite},
            )
            filas = cur.fetchall()
    for f in filas:
        f["tiempos"] = calcular_tiempos_orden(f["hora_reporte"], f["hora_inicio_reparacion"], f["hora_cierre"])
    return {"ordenes": filas, "replica": REPLICA_ID}


# --- 1. Reportar Falla (Docente) ---
@app.post("/api/v1/ordenes", status_code=201)
def reportar_falla(payload: ReporteFallaIn):
    ts = payload.fecha_hora or datetime.now()
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Bloqueo sobre el equipo para evitar órdenes duplicadas concurrentes
            cur.execute(
                "SELECT * FROM equipos WHERE id = %s FOR UPDATE",
                (payload.equipo_id,),
            )
            equipo = cur.fetchone()
            if not equipo:
                raise HTTPException(status_code=404, detail="Equipo no encontrado")
            _validar_no_anterior_equipo(cur, payload.equipo_id, ts)

            # Verificar si ya existe una orden activa para el mismo equipo
            cur.execute(
                "SELECT * FROM ordenes WHERE equipo_id = %s AND estado <> 'cerrada' ORDER BY id DESC LIMIT 1 FOR UPDATE",
                (payload.equipo_id,),
            )
            orden_activa = cur.fetchone()

            if orden_activa:
                # Vincular segundo reporte a la orden existente (mismo orden_id)
                cur.execute(
                    """
                    INSERT INTO bitacora_ordenes (orden_id, equipo_id, estado, responsable, detalle, fecha_hora)
                    VALUES (%s, %s, 'reporte_vinculado', %s, %s, %s)
                    """,
                    (
                        orden_activa["id"],
                        payload.equipo_id,
                        payload.responsable,
                        f"Segundo reporte vinculado: {payload.tipo_falla}",
                        ts,
                    ),
                )
                conn.commit()
                logger.info("Reporte vinculado a orden existente id=%s", orden_activa["id"])
                return {
                    "id": orden_activa["id"],
                    "vinculado": True,
                    "estado": orden_activa["estado"],
                    "equipo_id": payload.equipo_id,
                    "replica": REPLICA_ID,
                }

            # Crear nueva orden
            cur.execute(
                """
                INSERT INTO ordenes (equipo_id, tipo_falla, prioridad, estado, hora_reporte)
                VALUES (%s, %s, %s, 'abierta', %s)
                RETURNING *
                """,
                (payload.equipo_id, payload.tipo_falla, payload.prioridad, ts),
            )
            nueva_orden = cur.fetchone()

            cur.execute(
                """
                INSERT INTO bitacora_ordenes (orden_id, equipo_id, estado, responsable, detalle, fecha_hora)
                VALUES (%s, %s, 'abierta', %s, %s, %s)
                """,
                (
                    nueva_orden["id"],
                    payload.equipo_id,
                    payload.responsable,
                    f"Falla reportada: {payload.tipo_falla} (prioridad: {payload.prioridad})",
                    ts,
                ),
            )

            cur.execute(
                "UPDATE equipos SET estado_actual = 'falla_reportada' WHERE id = %s",
                (payload.equipo_id,),
            )
            conn.commit()
            logger.info("Orden creada id=%s equipo=%s", nueva_orden["id"], payload.equipo_id)
            return {
                "id": nueva_orden["id"],
                "vinculado": False,
                "estado": nueva_orden["estado"],
                "equipo_id": payload.equipo_id,
                "hora_reporte": ts.isoformat(),
                "replica": REPLICA_ID,
            }


# --- 2. Asignar Técnico (Coordinación) ---
@app.patch("/api/v1/ordenes/{orden_id}/asignar")
def asignar_orden(orden_id: int, payload: AsignarOrdenIn):
    ts = payload.fecha_hora or datetime.now()
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Bloqueo pesimista (FOR UPDATE) para resolver asignaciones simultáneas
            cur.execute("SELECT * FROM ordenes WHERE id = %s FOR UPDATE", (orden_id,))
            orden = cur.fetchone()
            if not orden:
                raise HTTPException(status_code=404, detail="Orden no encontrada")

            if not validar_transicion(orden["estado"], "asignada"):
                raise HTTPException(
                    status_code=409,
                    detail=f"No se puede asignar: la orden está '{orden['estado']}' (debe estar 'abierta').",
                )
            _validar_no_anterior_orden(cur, orden_id, ts)

            cur.execute(
                """
                UPDATE ordenes
                SET estado = 'asignada',
                    tecnico_asignado = %s,
                    hora_asignacion = %s,
                    version = version + 1
                WHERE id = %s
                """,
                (payload.tecnico, ts, orden_id),
            )
            cur.execute(
                """
                INSERT INTO bitacora_ordenes (orden_id, equipo_id, estado, responsable, detalle, fecha_hora)
                VALUES (%s, %s, 'asignada', %s, %s, %s)
                """,
                (
                    orden_id,
                    orden["equipo_id"],
                    payload.responsable,
                    f"Asignada al técnico {payload.tecnico}",
                    ts,
                ),
            )
            conn.commit()
            logger.info("Orden id=%s asignada a %s", orden_id, payload.tecnico)
            return {
                "id": orden_id,
                "estado": "asignada",
                "tecnico_asignado": payload.tecnico,
                "hora_asignacion": ts.isoformat(),
                "replica": REPLICA_ID,
            }


# --- 3. Iniciar Reparación (Técnico) ---
@app.patch("/api/v1/ordenes/{orden_id}/iniciar")
def iniciar_reparacion(orden_id: int, payload: IniciarReparacionIn):
    ts = payload.fecha_hora or datetime.now()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM ordenes WHERE id = %s FOR UPDATE", (orden_id,))
            orden = cur.fetchone()
            if not orden:
                raise HTTPException(status_code=404, detail="Orden no encontrada")

            if not validar_transicion(orden["estado"], "en_reparacion"):
                raise HTTPException(
                    status_code=409,
                    detail=f"No se puede iniciar la reparación: la orden está '{orden['estado']}' (debe estar 'asignada').",
                )
            _validar_no_anterior_orden(cur, orden_id, ts)

            cur.execute(
                """
                UPDATE ordenes
                SET estado = 'en_reparacion',
                    hora_inicio_reparacion = %s,
                    version = version + 1
                WHERE id = %s
                """,
                (ts, orden_id),
            )
            cur.execute(
                "UPDATE equipos SET estado_actual = 'en_reparacion' WHERE id = %s",
                (orden["equipo_id"],),
            )
            cur.execute(
                """
                INSERT INTO bitacora_ordenes (orden_id, equipo_id, estado, responsable, detalle, fecha_hora)
                VALUES (%s, %s, 'en_reparacion', %s, 'Inicio de trabajo técnico', %s)
                """,
                (orden_id, orden["equipo_id"], payload.responsable, ts),
            )
            conn.commit()
            logger.info("Orden id=%s en reparación", orden_id)
            return {
                "id": orden_id,
                "estado": "en_reparacion",
                "hora_inicio_reparacion": ts.isoformat(),
                "replica": REPLICA_ID,
            }


# --- 4. Cerrar Orden (Técnico - Idempotente) ---
@app.patch("/api/v1/ordenes/{orden_id}/cerrar")
def cerrar_orden(orden_id: int, payload: CerrarOrdenIn):
    ts = payload.fecha_hora or datetime.now()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM ordenes WHERE id = %s FOR UPDATE", (orden_id,))
            orden = cur.fetchone()
            if not orden:
                raise HTTPException(status_code=404, detail="Orden no encontrada")

            # Idempotencia: si ya está cerrada, no duplica anotación en bitácora
            if orden["estado"] == "cerrada":
                tiempos = calcular_tiempos_orden(
                    orden["hora_reporte"],
                    orden["hora_inicio_reparacion"],
                    orden["hora_cierre"],
                )
                logger.info("Cierre repetido ignorado idempotentemente para orden id=%s", orden_id)
                return {
                    "id": orden_id,
                    "estado": "cerrada",
                    "procesado": False,
                    "mensaje": "La orden ya se encontraba cerrada; no se duplicó el registro en bitácora.",
                    "tiempos": tiempos,
                    "replica": REPLICA_ID,
                }

            if not validar_transicion(orden["estado"], "cerrada"):
                raise HTTPException(
                    status_code=409,
                    detail=f"No se puede cerrar: la orden está '{orden['estado']}' (debe estar 'en_reparacion').",
                )
            _validar_no_anterior_orden(cur, orden_id, ts)

            tiempos = calcular_tiempos_orden(
                orden["hora_reporte"],
                orden["hora_inicio_reparacion"],
                ts,
            )

            try:
                cur.execute(
                    """
                    INSERT INTO bitacora_ordenes (orden_id, equipo_id, estado, responsable, detalle, fecha_hora)
                    VALUES (%s, %s, 'cerrada', %s, %s, %s)
                    """,
                    (
                        orden_id,
                        orden["equipo_id"],
                        payload.responsable,
                        payload.trabajo_realizado,
                        ts,
                    ),
                )
            except psycopg.errors.UniqueViolation:
                conn.rollback()
                return {
                    "id": orden_id,
                    "estado": "cerrada",
                    "procesado": False,
                    "mensaje": "Cierre concurrente detectado; se conserva una única anotación.",
                    "replica": REPLICA_ID,
                }

            cur.execute(
                """
                UPDATE ordenes
                SET estado = 'cerrada',
                    trabajo_realizado = %s,
                    hora_cierre = %s,
                    version = version + 1
                WHERE id = %s
                """,
                (payload.trabajo_realizado, ts, orden_id),
            )
            cur.execute(
                "UPDATE equipos SET estado_actual = 'disponible' WHERE id = %s",
                (orden["equipo_id"],),
            )
            conn.commit()
            logger.info("Orden id=%s cerrada correctamente", orden_id)
            return {
                "id": orden_id,
                "estado": "cerrada",
                "procesado": True,
                "trabajo_realizado": payload.trabajo_realizado,
                "hora_cierre": ts.isoformat(),
                "tiempos": tiempos,
                "replica": REPLICA_ID,
            }


# --- 5. Detalle y Tiempos de una Orden ---
@app.get("/api/v1/ordenes/{orden_id}")
def detalle_orden(orden_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM ordenes WHERE id = %s", (orden_id,))
            orden = cur.fetchone()
            if not orden:
                raise HTTPException(status_code=404, detail="Orden no encontrada")

            cur.execute(
                "SELECT * FROM bitacora_ordenes WHERE orden_id = %s ORDER BY fecha_hora, id",
                (orden_id,),
            )
            bitacora = cur.fetchall()

            tiempos = calcular_tiempos_orden(
                orden["hora_reporte"],
                orden["hora_inicio_reparacion"],
                orden["hora_cierre"],
            )
            return {
                "orden": orden,
                "tiempos": tiempos,
                "bitacora": bitacora,
                "replica": REPLICA_ID,
            }


# --- 6. Consulta de Coordinación por Laboratorio, Fecha y Hora ---
@app.get("/api/v1/laboratorios/{laboratorio}/disponibilidad")
def consultar_disponibilidad(
    laboratorio: str,
    fecha_hora: Optional[datetime] = Query(
        default=None,
        description="Fecha y hora de consulta en formato ISO-8601 (ej. 2026-12-02T09:30:00). Si se omite, usa la ficha actual.",
    ),
):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM equipos WHERE laboratorio = %s ORDER BY id",
                (laboratorio,),
            )
            equipos = cur.fetchall()
            if not equipos:
                raise HTTPException(status_code=404, detail="Laboratorio sin equipos registrados")

            detalle_equipos = []
            conteo = {"disponible": 0, "falla_reportada": 0, "en_reparacion": 0}

            if fecha_hora is None:
                # Consulta rápida desde la ficha materializada
                for eq in equipos:
                    est = eq["estado_actual"]
                    conteo[est] = conteo.get(est, 0) + 1
                    detalle_equipos.append({**eq, "estado_evaluado": est})
            else:
                # Consulta histórica exacta reconstruida desde bitácora
                for eq in equipos:
                    cur.execute(
                        """
                        SELECT estado FROM bitacora_ordenes
                        WHERE equipo_id = %s AND fecha_hora <= %s
                          AND estado <> 'reporte_vinculado'
                        ORDER BY fecha_hora DESC, id DESC
                        LIMIT 1
                        """,
                        (eq["id"], fecha_hora),
                    )
                    ultimo = cur.fetchone()
                    est = MAPEO_ESTADO_EQUIPO.get(ultimo["estado"], "disponible") if ultimo else "disponible"
                    conteo[est] = conteo.get(est, 0) + 1
                    detalle_equipos.append({**eq, "estado_evaluado": est})

            # Órdenes pendientes en ese laboratorio ordenadas por prioridad
            if fecha_hora is None:
                cur.execute(
                    """
                    SELECT o.*, e.codigo AS equipo_codigo
                    FROM ordenes o
                    JOIN equipos e ON e.id = o.equipo_id
                    WHERE e.laboratorio = %s AND o.estado <> 'cerrada'
                    """,
                    (laboratorio,),
                )
            else:
                cur.execute(
                    """
                    SELECT o.*, e.codigo AS equipo_codigo
                    FROM ordenes o
                    JOIN equipos e ON e.id = o.equipo_id
                    WHERE e.laboratorio = %s
                      AND o.hora_reporte <= %s
                      AND (o.hora_cierre IS NULL OR o.hora_cierre > %s)
                    """,
                    (laboratorio, fecha_hora, fecha_hora),
                )
            pendientes = cur.fetchall()
            pendientes.sort(key=lambda r: (PRIORIDAD_PESO.get(r["prioridad"], 9), r["hora_reporte"]))

            # MTTR: solo reparaciones terminadas
            cur.execute(
                """
                SELECT EXTRACT(EPOCH FROM (o.hora_cierre - o.hora_inicio_reparacion)) / 60.0 AS dur_min
                FROM ordenes o
                JOIN equipos e ON e.id = o.equipo_id
                WHERE e.laboratorio = %s
                  AND o.estado = 'cerrada'
                  AND o.hora_inicio_reparacion IS NOT NULL
                  AND o.hora_cierre IS NOT NULL
                """,
                (laboratorio,),
            )
            duraciones = [float(r["dur_min"]) for r in cur.fetchall()]
            mttr = calcular_mttr(duraciones)

            return {
                "laboratorio": laboratorio,
                "fecha_consulta": fecha_hora.isoformat() if fecha_hora else "actual",
                "resumen": {
                    "total_equipos": len(equipos),
                    "disponibles": conteo["disponible"],
                    "falla_reportada": conteo["falla_reportada"],
                    "en_reparacion": conteo["en_reparacion"],
                    "mttr_minutos": mttr if mttr is not None else "sin datos",
                },
                "equipos": detalle_equipos,
                "ordenes_pendientes": pendientes,
                "replica": REPLICA_ID,
            }


# --- 7. Verificación ficha vs. bitácora (registro del estado del equipo) ---
@app.get("/api/v1/laboratorios/{laboratorio}/consistencia")
def verificar_consistencia(laboratorio: str):
    """Compara el estado guardado en la ficha (equipos.estado_actual) con el estado calculado
    a partir del último evento de la bitácora de cada equipo. Se usa al final de la prueba de
    escalamiento y en la demostración para mostrar que no hay discrepancias."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.id, e.codigo, e.estado_actual AS estado_ficha,
                       b.estado AS ultimo_evento, b.fecha_hora AS fecha_ultimo_evento
                FROM equipos e
                LEFT JOIN LATERAL (
                    SELECT estado, fecha_hora FROM bitacora_ordenes
                    WHERE equipo_id = e.id AND estado <> 'reporte_vinculado'
                    ORDER BY fecha_hora DESC, id DESC
                    LIMIT 1
                ) b ON TRUE
                WHERE e.laboratorio = %s
                ORDER BY e.id
                """,
                (laboratorio,),
            )
            filas = cur.fetchall()
    if not filas:
        raise HTTPException(status_code=404, detail="Laboratorio sin equipos registrados")
    detalle = []
    for f in filas:
        calculado = MAPEO_ESTADO_EQUIPO.get(f["ultimo_evento"], "disponible") if f["ultimo_evento"] else "disponible"
        detalle.append({**f, "estado_bitacora": calculado, "coincide": calculado == f["estado_ficha"]})
    discrepancias = sum(1 for d in detalle if not d["coincide"])
    return {
        "laboratorio": laboratorio,
        "resumen": {"equipos": len(detalle), "coinciden": len(detalle) - discrepancias, "discrepancias": discrepancias},
        "equipos": detalle,
        "replica": REPLICA_ID,
    }
