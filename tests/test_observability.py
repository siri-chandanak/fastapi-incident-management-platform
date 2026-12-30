from fastapi import FastAPI
from fastapi.testclient import TestClient

from incident_platform.core.observability import (
    ObservabilityMiddleware,
    metrics_router,
)


def create_test_app():

    app = FastAPI()

    app.add_middleware(ObservabilityMiddleware)

    app.include_router(metrics_router)

    @app.get("/probe/{item_id}")
    async def probe(item_id: str):
        return {"id": item_id}

    return app


def test_request_id_generated():

    with TestClient(create_test_app()) as client:
        response = client.get("/probe/example")

        assert response.status_code == 200

        assert response.headers["X-Request-ID"]


def test_request_id_preserved():

    with TestClient(create_test_app()) as client:
        response = client.get(
            "/probe/example",
            headers={
                "X-Request-ID": "test-request-123",
            },
        )

        assert response.headers["X-Request-ID"] == "test-request-123"


def test_invalid_request_id_replaced():

    with TestClient(create_test_app()) as client:
        response = client.get(
            "/probe/example",
            headers={
                "X-Request-ID": "invalid request id",
            },
        )

        assert response.headers["X-Request-ID"] != "invalid request id"


def test_metrics_endpoint():

    with TestClient(create_test_app()) as client:
        client.get("/probe/example")

        response = client.get("/metrics")

        assert response.status_code == 200

        assert "incident_http_requests_total" in response.text

        assert 'route="/probe/{item_id}"' in response.text

        assert 'route="/probe/example"' not in response.text


def test_unexpected_error_includes_request_id():

    from incident_platform.core.error_handlers import (
        register_exception_handlers,
    )

    app = create_test_app()

    register_exception_handlers(app)

    @app.get("/error-test")
    async def error_test():
        raise RuntimeError("Test server failure")

    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as client:
        response = client.get(
            "/error-test",
            headers={
                "X-Request-ID": "error-test-123",
            },
        )

        assert response.status_code == 500

        assert response.headers["X-Request-ID"] == "error-test-123"
