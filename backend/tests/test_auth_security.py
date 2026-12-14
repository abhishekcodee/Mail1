def test_login_success_and_me(client, auth):
    res = client.get("/api/auth/me", headers=auth)
    assert res.status_code == 200
    assert res.json["user"]["email"] == "admin@example.com"
    assert "password_hash" not in res.json["user"]


def test_login_wrong_password(client):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "nope"})
    assert res.status_code == 401


def test_protected_routes_require_token(client):
    for method, url in [("get", "/api/campaigns"), ("post", "/api/campaigns"), ("get", "/api/dashboard/stats"),
                        ("get", "/api/smtp"), ("get", "/api/logs"), ("post", "/api/recipients/parse")]:
        res = getattr(client, method)(url)
        assert res.status_code == 401, url
    res = client.get("/api/campaigns", headers={"Authorization": "Bearer garbage"})
    assert res.status_code == 401


def test_password_is_hashed(app):
    from app.models import User
    from app.database import db
    u = db.session.query(User).first()
    assert u.password_hash.startswith("scrypt:")
    assert "CorrectHorse123" not in u.password_hash


def test_change_password(client, auth):
    res = client.post("/api/auth/change-password", headers=auth,
                      json={"current_password": "CorrectHorse123", "new_password": "AnotherPass456"})
    assert res.status_code == 200
    assert client.post("/api/auth/login", json={"email": "admin@example.com", "password": "AnotherPass456"}).status_code == 200


def test_cors_allows_frontend_only(client):
    res = client.options("/api/campaigns", headers={"Origin": "http://localhost:5173",
                                                    "Access-Control-Request-Method": "GET"})
    assert res.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"
    res = client.options("/api/campaigns", headers={"Origin": "https://evil.example",
                                                    "Access-Control-Request-Method": "GET"})
    assert "Access-Control-Allow-Origin" not in res.headers


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200 and res.json["database"] is True


def test_cron_tick_requires_secret(client, app):
    assert client.post("/api/cron/tick").status_code == 403
    app.config["CRON_SECRET"] = "s3cret-value"
    assert client.post("/api/cron/tick", headers={"X-Cron-Secret": "wrong"}).status_code == 403
    res = client.post("/api/cron/tick", headers={"X-Cron-Secret": "s3cret-value"})
    assert res.status_code == 200 and res.json["mode"] == "inline"


def test_rate_limit_on_login(monkeypatch):
    from app import create_app
    from app.config import TestingConfig
    from app.database import db
    monkeypatch.setattr(TestingConfig, "RATELIMIT_ENABLED", True)
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        c = app.test_client()
        codes = [c.post("/api/auth/login", json={"email": "x@example.com", "password": "y"}).status_code
                 for _ in range(12)]
        assert codes[:10] == [401] * 10
        assert codes[-1] == 429
        db.session.remove()
        db.drop_all()
