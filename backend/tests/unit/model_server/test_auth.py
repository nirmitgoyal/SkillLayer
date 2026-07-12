from unittest.mock import patch

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from model_server import auth as model_server_auth
from model_server.constants import GPUStatus
from model_server.main import get_model_app


def _client_with_token(token: str, monkeypatch: MonkeyPatch) -> TestClient:
    monkeypatch.setattr(model_server_auth, "MODEL_SERVER_AUTH_TOKEN", token)
    return TestClient(get_model_app())


def test_health_endpoint_does_not_require_auth(monkeypatch) -> None:
    client = _client_with_token("secret-token", monkeypatch)

    response = client.get("/api/health")

    assert response.status_code == 200


def test_protected_endpoint_rejects_missing_auth(monkeypatch) -> None:
    client = _client_with_token("secret-token", monkeypatch)

    response = client.get("/api/gpu-status")

    assert response.status_code == 401


def test_protected_endpoint_rejects_wrong_auth(monkeypatch) -> None:
    client = _client_with_token("secret-token", monkeypatch)

    response = client.get(
        "/api/gpu-status",
        headers={"Authorization": "Bearer wrong-token"},
    )

    assert response.status_code == 401


def test_protected_endpoint_accepts_configured_auth(monkeypatch) -> None:
    client = _client_with_token("secret-token", monkeypatch)

    with patch(
        "model_server.management_endpoints.get_gpu_type",
        return_value=GPUStatus.NONE,
    ):
        response = client.get(
            "/api/gpu-status",
            headers={"Authorization": "Bearer secret-token"},
        )

    assert response.status_code == 200
    assert response.json() == {"gpu_available": False, "type": GPUStatus.NONE}
