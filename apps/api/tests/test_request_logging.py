import re


def test_request_id_is_generated_and_returned(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    request_id = response.headers.get("X-Request-ID")
    assert request_id
    assert re.fullmatch(r"[0-9a-f-]{36}", request_id)


def test_valid_request_id_is_preserved(client):
    request_id = "portfolio-test_123"
    response = client.get("/api/v1/health", headers={"X-Request-ID": request_id})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == request_id


def test_invalid_request_id_is_replaced(client):
    response = client.get("/api/v1/health", headers={"X-Request-ID": "bad id\r\nforged"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "bad id\r\nforged"
    assert re.fullmatch(r"[0-9a-f-]{36}", response.headers["X-Request-ID"])
