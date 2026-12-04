from fastapi.testclient import TestClient
from app.main import app
from app.database import get_connection

client = TestClient(app)


def reset_db():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE bitacora_ordenes, ordenes, equipos RESTART IDENTITY CASCADE")
            cur.execute(
                """
                INSERT INTO equipos (codigo, nombre, sede, laboratorio, estado_actual) VALUES
                ('EQ-LAB1-01', 'Estación 01', 'Sede Ingeniería', 'Lab-Redes-1', 'disponible'),
                ('EQ-LAB1-02', 'Estación 02', 'Sede Ingeniería', 'Lab-Redes-1', 'disponible'),
                ('EQ-LAB1-03', 'Osciloscopio 03', 'Sede Ingeniería', 'Lab-Redes-1', 'disponible')
                """
            )
            conn.commit()


def test_flujo_completo_ficha_e_idempotencia_cierre():
    reset_db()

    # 1. 08:00 - Reportar falla
    r1 = client.post(
        "/api/v1/ordenes",
        json={
            "equipo_id": 1,
            "tipo_falla": "No enciende fuente de poder",
            "prioridad": "alta",
            "responsable": "docente_1",
            "fecha_hora": "2026-12-02T08:00:00",
        },
    )
    assert r1.status_code == 201
    orden_id = r1.json()["id"]

    # 1b. Segundo reporte de la misma falla se vincula a la misma orden
    r1_dup = client.post(
        "/api/v1/ordenes",
        json={
            "equipo_id": 1,
            "tipo_falla": "Confirma equipo sin encendido",
            "prioridad": "alta",
            "responsable": "docente_2",
            "fecha_hora": "2026-12-02T08:05:00",
        },
    )
    assert r1_dup.status_code == 201
    assert r1_dup.json()["id"] == orden_id
    assert r1_dup.json()["vinculado"] is True

    # 2. 08:15 - Asignar orden
    r2 = client.patch(
        f"/api/v1/ordenes/{orden_id}/asignar",
        json={
            "tecnico": "tecnico_1",
            "responsable": "coord_1",
            "fecha_hora": "2026-12-02T08:15:00",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["estado"] == "asignada"

    # 3. 09:00 - Iniciar reparación
    r3 = client.patch(
        f"/api/v1/ordenes/{orden_id}/iniciar",
        json={"responsable": "tecnico_1", "fecha_hora": "2026-12-02T09:00:00"},
    )
    assert r3.status_code == 200
    assert r3.json()["estado"] == "en_reparacion"

    # 4. 09:30 - Consulta de coordinación: 2 disponibles, 1 en reparación
    r_0930 = client.get(
        "/api/v1/laboratorios/Lab-Redes-1/disponibilidad",
        params={"fecha_hora": "2026-12-02T09:30:00"},
    )
    assert r_0930.status_code == 200
    res_0930 = r_0930.json()["resumen"]
    assert res_0930["disponibles"] == 2
    assert res_0930["en_reparacion"] == 1

    # 5. 10:30 - Cerrar orden
    r4 = client.patch(
        f"/api/v1/ordenes/{orden_id}/cerrar",
        json={
            "responsable": "tecnico_1",
            "trabajo_realizado": "Reemplazo de fuente ATX 500W",
            "fecha_hora": "2026-12-02T10:30:00",
        },
    )
    assert r4.status_code == 200
    data_cierre = r4.json()
    assert data_cierre["procesado"] is True
    assert data_cierre["tiempos"]["minutos_reparacion"] == 90.0
    assert data_cierre["tiempos"]["minutos_fuera_servicio"] == 150.0

    # 6. Repetir envío de cierre (idempotencia)
    r4_rep = client.patch(
        f"/api/v1/ordenes/{orden_id}/cerrar",
        json={
            "responsable": "tecnico_1",
            "trabajo_realizado": "Reemplazo de fuente ATX 500W",
            "fecha_hora": "2026-12-02T10:30:00",
        },
    )
    assert r4_rep.status_code == 200
    assert r4_rep.json()["procesado"] is False

    # 7. Consulta final: 3 disponibles y MTTR = 90.0
    r_final = client.get("/api/v1/laboratorios/Lab-Redes-1/disponibilidad")
    assert r_final.status_code == 200
    assert r_final.json()["resumen"]["disponibles"] == 3
    assert r_final.json()["resumen"]["mttr_minutos"] == 90.0
    # El tablero muestra el equipo reparado como disponible
    eq1 = [e for e in r_final.json()["equipos"] if e["id"] == 1][0]
    assert eq1["estado_evaluado"] == "disponible"

    # La ficha del equipo coincide con el estado calculado desde la bitácora
    r_cons = client.get("/api/v1/laboratorios/Lab-Redes-1/consistencia")
    assert r_cons.status_code == 200
    assert r_cons.json()["resumen"]["discrepancias"] == 0

    # 8. Verificación directa en PostgreSQL: exactamente 1 cierre en bitácora
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS total FROM bitacora_ordenes WHERE orden_id = %s AND estado = 'cerrada'",
                (orden_id,),
            )
            assert cur.fetchone()["total"] == 1


def test_rechaza_horas_incoherentes_y_acciones_fuera_de_orden():
    reset_db()
    r = client.post("/api/v1/ordenes", json={
        "equipo_id": 2, "tipo_falla": "Pantalla negra", "prioridad": "media",
        "responsable": "docente_1", "fecha_hora": "2026-12-02T10:00:00"})
    oid = r.json()["id"]
    # Iniciar sin asignar: 409 con mensaje explicativo
    r = client.patch(f"/api/v1/ordenes/{oid}/iniciar", json={"responsable": "tecnico_1", "fecha_hora": "2026-12-02T10:30:00"})
    assert r.status_code == 409
    # Asignar con hora anterior al reporte: 422
    r = client.patch(f"/api/v1/ordenes/{oid}/asignar", json={
        "tecnico": "tecnico_1", "responsable": "coord_1", "fecha_hora": "2026-12-02T09:00:00"})
    assert r.status_code == 422
    # El listado del tablero muestra la orden abierta con su equipo
    lst = client.get("/api/v1/ordenes", params={"laboratorio": "Lab-Redes-1"}).json()["ordenes"]
    assert lst[0]["id"] == oid and lst[0]["estado"] == "abierta" and lst[0]["equipo_codigo"] == "EQ-LAB1-02"
    labs = client.get("/api/v1/laboratorios").json()["laboratorios"]
    assert labs[0]["laboratorio"] == "Lab-Redes-1" and labs[0]["falla_reportada"] == 1
