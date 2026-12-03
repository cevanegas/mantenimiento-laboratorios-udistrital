from datetime import datetime
import pytest
from app.domain import (
    validar_transicion,
    calcular_tiempos_orden,
    calcular_mttr,
    determinar_estado_equipo_en_fecha,
)


def test_transiciones_validas_ciclo_completo():
    assert validar_transicion("abierta", "asignada") is True
    assert validar_transicion("asignada", "en_reparacion") is True
    assert validar_transicion("en_reparacion", "cerrada") is True


def test_transiciones_invalidas_y_cierre_repetido():
    assert validar_transicion("abierta", "cerrada") is False
    assert validar_transicion("asignada", "asignada") is False
    assert validar_transicion("cerrada", "cerrada") is False
    assert validar_transicion("cerrada", "en_reparacion") is False


def test_calculo_tiempos_ficha_90_y_150_minutos():
    reporte = datetime(2026, 12, 2, 8, 0, 0)
    inicio = datetime(2026, 12, 2, 9, 0, 0)
    cierre = datetime(2026, 12, 2, 10, 30, 0)

    tiempos = calcular_tiempos_orden(reporte, inicio, cierre)
    assert tiempos["minutos_reparacion"] == 90.0
    assert tiempos["minutos_fuera_servicio"] == 150.0


def test_calculo_tiempos_orden_abierta_devuelve_none():
    reporte = datetime(2026, 12, 2, 8, 0, 0)
    tiempos = calcular_tiempos_orden(reporte, None, None)
    assert tiempos["minutos_reparacion"] is None
    assert tiempos["minutos_fuera_servicio"] is None


def test_mttr_con_y_sin_reparaciones():
    assert calcular_mttr([]) is None
    assert calcular_mttr([90.0]) == 90.0
    assert calcular_mttr([90.0, 30.0]) == 60.0


def test_reconstruccion_estado_equipo_desde_bitacora():
    bitacora = [
        {"id": 1, "estado": "abierta", "fecha_hora": datetime(2026, 12, 2, 8, 0)},
        {"id": 2, "estado": "asignada", "fecha_hora": datetime(2026, 12, 2, 8, 15)},
        {"id": 3, "estado": "en_reparacion", "fecha_hora": datetime(2026, 12, 2, 9, 0)},
        {"id": 4, "estado": "cerrada", "fecha_hora": datetime(2026, 12, 2, 10, 30)},
    ]
    assert determinar_estado_equipo_en_fecha(bitacora, datetime(2026, 12, 2, 7, 50)) == "disponible"
    assert determinar_estado_equipo_en_fecha(bitacora, datetime(2026, 12, 2, 8, 30)) == "falla_reportada"
    assert determinar_estado_equipo_en_fecha(bitacora, datetime(2026, 12, 2, 9, 30)) == "en_reparacion"
    assert determinar_estado_equipo_en_fecha(bitacora, datetime(2026, 12, 2, 10, 30)) == "disponible"
