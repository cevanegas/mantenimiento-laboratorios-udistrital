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
    ]
    for ruta in esperados:
        assert ruta in paths, f"Falta endpoint en contrato OpenAPI: {ruta}"
