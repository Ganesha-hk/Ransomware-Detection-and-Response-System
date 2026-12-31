import time
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from app.api.main import create_app


def authenticated_app(config_path, monkeypatch):
    monkeypatch.setenv("RDRS_AUTH_MODE", "google")
    monkeypatch.setenv("RDRS_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    return create_app(config_path)


def login(client, app, verified=True):
    app.state.google.authorize_access_token = AsyncMock(
        return_value={
            "userinfo": {
                "sub": "google-123",
                "email": "viewer@gmail.com",
                "email_verified": verified,
                "name": "Viewer",
            }
        }
    )
    return client.get("/auth/callback", follow_redirects=False)


def test_private_routes_and_signup(config_path, monkeypatch):
    app = authenticated_app(config_path, monkeypatch)
    with TestClient(app) as c:
        assert c.get("/", follow_redirects=False).headers["location"] == "/login"
        for path in ["/status", "/events", "/reports", "/docs", "/openapi.json", "/settings"]:
            assert c.get(path).status_code == 401
        assert c.get("/health").status_code == 200
        assert "Create your account" in c.get("/signup").text
        assert "Continue with Google" in c.get("/login").text
        assert (
            c.get("/auth/callback", follow_redirects=False)
            .headers["location"]
            .startswith("/login?error=")
        )


def test_verified_user_csrf_permissions_logout(config_path, monkeypatch):
    app = authenticated_app(config_path, monkeypatch)
    with TestClient(app) as c:
        assert "/login?error" in login(c, app, False).headers["location"]
        assert c.get("/status").status_code == 401
        assert login(c, app).headers["location"] == "/"
        assert c.get("/status").status_code == 200
        me = c.get("/auth/me").json()
        assert me["user"]["email"] == "viewer@gmail.com"
        assert not me["admin"]
        headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF-Token": me["user"]["csrf"]}
        assert c.post("/scan", json={"root": "/sandbox"}, headers=headers).status_code == 403
        body = {"formats": ["json"], "start": "2000-01-01T00:00:00Z", "end": "2000-01-02T00:00:00Z"}
        assert c.post("/reports/selection", json=body).status_code == 403
        assert c.post("/reports/selection", json=body, headers=headers).status_code == 200
        cookie = c.cookies.get("rdrs_session")
        assert c.post("/auth/logout", headers=headers).status_code == 200
        c.cookies.set("rdrs_session", cookie)
        assert c.get("/status").status_code == 401


def test_expiry_and_public_fail_closed(config_path, monkeypatch):
    app = authenticated_app(config_path, monkeypatch)
    with TestClient(app) as c:
        login(c, app)
        for user in app.state.accounts.sessions.values():
            user["expires"] = time.time() - 1
        assert c.get("/status").status_code == 401
    monkeypatch.setenv("RDRS_PUBLIC_URL", "http://demo.onrender.com")
    import pytest

    with pytest.raises(ValueError):
        create_app(config_path)
