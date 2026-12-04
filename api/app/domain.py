from datetime import datetime
from typing import Optional, List, Dict

TRANSICIONES_VALIDAS = {
    "abierta": {"asignada"},
    "asignada": {"en_reparacion"},
    "en_reparacion": {"cerrada"},
    "cerrada": set(),
}

MAPEO_ESTADO_EQUIPO = {
    "abierta": "falla_reportada",
    "reporte_vinculado": "falla_reportada",
    "asignada": "falla_reportada",
    "en_reparacion": "en_reparacion",
    "cerrada": "disponible",
}

PRIORIDAD_PESO = {"critica": 1, "alta": 2, "media": 3, "baja": 4}


def validar_transicion(estado_actual: str, nuevo_estado: str) -> bool:
    if estado_actual not in TRANSICIONES_VALIDAS:
        return False
    return nuevo_estado in TRANSICIONES_VALIDAS[estado_actual]


def calcular_tiempos_orden(
    hora_reporte: datetime,
    hora_inicio_reparacion: Optional[datetime],
    hora_cierre: Optional[datetime],
) -> Dict[str, Optional[float]]:
    if hora_cierre is None:
        return {
            "minutos_reparacion": None,
            "minutos_fuera_servicio": None,
        }
    if hora_cierre < hora_reporte:
        raise ValueError("La hora de cierre no puede ser anterior a la hora de reporte.")

    minutos_fuera_servicio = round((hora_cierre - hora_reporte).total_seconds() / 60.0, 2)

    minutos_reparacion = None
    if hora_inicio_reparacion is not None:
        if hora_cierre < hora_inicio_reparacion:
            raise ValueError("La hora de cierre no puede ser anterior al inicio de reparación.")
        minutos_reparacion = round((hora_cierre - hora_inicio_reparacion).total_seconds() / 60.0, 2)

    return {
        "minutos_reparacion": minutos_reparacion,
        "minutos_fuera_servicio": minutos_fuera_servicio,
    }


def calcular_mttr(reparaciones_terminadas_min: List[float]) -> Optional[float]:
    if not reparaciones_terminadas_min:
        return None
    return round(sum(reparaciones_terminadas_min) / len(reparaciones_terminadas_min), 2)


def determinar_estado_equipo_en_fecha(
    eventos_bitacora: List[Dict],
    fecha_consulta: datetime,
) -> str:
    """
    Reconstruye el estado de un equipo en una fecha/hora puntual a partir de la bitácora.
    Si no hay eventos previos o el último evento fue 'cerrada', el equipo está 'disponible'.
    """
    # Un 'reporte_vinculado' no cambia el estado del equipo (la orden sigue su curso):
    # se excluye para no "devolver" un equipo en reparación a 'falla_reportada'.
    eventos_previos = [
        e for e in eventos_bitacora
        if e["fecha_hora"] <= fecha_consulta and e["estado"] != "reporte_vinculado"
    ]
    if not eventos_previos:
        return "disponible"
    ultimo = sorted(eventos_previos, key=lambda x: (x["fecha_hora"], x.get("id", 0)))[-1]
    return MAPEO_ESTADO_EQUIPO.get(ultimo["estado"], "disponible")
