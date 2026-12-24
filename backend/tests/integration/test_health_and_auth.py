from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app_name"] == "StackMind"
    assert data["database"] == "connected"
    assert "X-Process-Time-Ms" in response.headers


def test_register_login_and_me_flow(client: TestClient) -> None:
    reg_payload = {
        "email": "developer@stackmind.dev",
        "username": "stackdev",
        "password": "StrongPassword123!",
    }
    reg_res = client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_res.status_code == 201
    user_data = reg_res.json()
    assert user_data["email"] == reg_payload["email"]
    assert user_data["username"] == reg_payload["username"]
    assert user_data["github_connected"] is False

    # Duplicate registration should fail with 409
    dup_res = client.post("/api/v1/auth/register", json=reg_payload)
    assert dup_res.status_code == 409

    # Login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": reg_payload["email"], "password": reg_payload["password"]},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    assert token

    # Authenticated /me
    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "stackdev"


def test_me_requires_auth(client: TestClient) -> None:
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401
