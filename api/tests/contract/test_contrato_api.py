from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_contrato_openapi_endpoints_requeridos():
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]

    esperados = [
        "/salud",
        "/api/v1/equipos",
        "/api/v1/ordenes",
        "/api/v1/ordenes/{orden_id}",
        "/api/v1/ordenes/{orden_id}/asignar",
        "/api/v1/ordenes/{orden_id}/iniciar",
        "/api/v1/ordenes/{orden_id}/cerrar",
        "/api/v1/laboratorios/{laboratorio}/disponibilidad",
        "/metricas",
        "/api/v1/laboratorios/{laboratorio}/consistencia",
        "/api/v1/laboratorios",
    ]
    for ruta in esperados:
        assert ruta in paths, f"Falta endpoint en contrato OpenAPI: {ruta}"


def test_contrato_esquema_reporte_falla():
    """El contrato exige los campos del reporte y restringe la prioridad."""
    esquema = client.get("/openapi.json").json()["components"]["schemas"]["ReporteFallaIn"]
    assert set(["equipo_id", "tipo_falla", "prioridad", "responsable"]) <= set(esquema["required"])
    assert esquema["properties"]["prioridad"]["pattern"] == "^(baja|media|alta|critica)$"


def test_contrato_rechaza_prioridad_invalida_sin_tocar_bd():
    resp = client.post("/api/v1/ordenes", json={
        "equipo_id": 1, "tipo_falla": "No enciende", "prioridad": "urgentisima", "responsable": "docente_1",
    })
    assert resp.status_code == 422
