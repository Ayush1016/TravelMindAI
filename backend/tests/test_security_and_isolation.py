from datetime import date, timedelta


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_unauthenticated_access_rejected(client):
    assert client.get("/api/trips").status_code == 401
    assert client.get("/api/bookings").status_code == 401
    assert client.get("/api/documents").status_code == 401


def test_user_data_isolation(client, monkeypatch):
    async def fake_weather(city, start_date=None, end_date=None):
        return {"city": city, "data_label": "mocked", "source": "Open-Meteo", "last_updated": "now", "daily": [], "advisory": "ok"}

    async def fake_resolve(place):
        return {"name": place, "latitude": 42.36, "longitude": -71.05, "is_verified": True, "source": "mock"}

    async def fake_route(o, d):
        return {"origin": o, "destination": d, "distance_km": 300, "duration_text": "4h", "source": "mock", "last_updated": "now"}

    async def fake_places(dest):
        return {"destination": dest, "source": "openstreetmap_overpass", "places": [{"name": "Freedom Trail", "category": "sightseeing", "description": "Historic walk", "address": "Boston", "latitude": 42.36, "longitude": -71.05, "opening_hours": "", "estimated_duration_mins": 60, "best_time": "Morning", "is_indoor": False, "provider_id": "osm:way/1", "source": "openstreetmap_overpass"}]}

    monkeypatch.setattr("app.services.weather.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.tools.fetch_weather", fake_weather)
    monkeypatch.setattr("app.agent.graph.fetch_real_places", fake_places)
    monkeypatch.setattr("app.agent.tools.compute_route", fake_route)

    r1 = client.post(
        "/api/auth/register",
        json={"email": "usera@example.com", "full_name": "User A", "password": "Password123!"},
    )
    r2 = client.post(
        "/api/auth/register",
        json={"email": "userb@example.com", "full_name": "User B", "password": "Password123!"},
    )
    h1 = {"Authorization": f"Bearer {r1.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    trip = client.post(
        "/api/trips/plan",
        headers=h1,
        json={
            "origin": "NYC",
            "destination": "Boston",
            "start_date": _future(2),
            "end_date": _future(4),
            "budget": 600,
            "currency": "USD",
            "interests": ["food"],
        },
    ).json()

    # User B cannot view, replan, or delete User A's trip
    assert client.get(f"/api/trips/{trip['id']}", headers=h2).status_code == 404
    assert (
        client.post(
            f"/api/trips/{trip['id']}/replan",
            headers=h2,
            json={"reason": "custom", "details": "hijack"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/trips/{trip['id']}", headers=h2).status_code == 404


def test_input_validation_rejects_bad_payloads(client):
    r = client.post(
        "/api/auth/register",
        json={"email": "val@example.com", "full_name": "Val", "password": "Password123!"},
    )
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    bad_trip = client.post(
        "/api/trips/plan",
        headers=h,
        json={
            "origin": "A",
            "destination": "B",
            "start_date": "invalid-date",
            "end_date": "2026-09-02",
            "budget": -100,
        },
    )
    assert bad_trip.status_code == 422

    bad_pdf = client.post(
        "/api/documents/extract",
        headers=h,
        files={"file": ("notes.txt", b"not a pdf", "text/plain")},
    )
    assert bad_pdf.status_code == 400


def test_security_settings_validation(monkeypatch):
    import pytest
    from pydantic import ValidationError
    from app.config import Settings

    # 1. Missing JWT_SECRET_KEY must fail without hardcoded fallback
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="development")

    # 2. Short or placeholder JWT_SECRET_KEY must fail
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", jwt_secret_key="short-secret", database_url="postgresql+psycopg://app_user:StrongPass_1234@postgres:5432/travelmind")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", jwt_secret_key="change-this-to-a-strong-random-secret-in-local-env", database_url="postgresql+psycopg://app_user:StrongPass_1234@postgres:5432/travelmind")

    # 3. Wildcard CORS must be rejected when allow_credentials=True
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key="xK9#pL2$mQ7!vR4&zN8@wT5^yB1*cF6+",
            cors_origins="*",
            database_url="postgresql+psycopg://app_user:StrongPass_1234@postgres:5432/travelmind",
        )

    # 4. Weak/default PG credentials or SQLite must fail in production
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key="xK9#pL2$mQ7!vR4&zN8@wT5^yB1*cF6+",
            cors_origins="https://travelmind.example.com",
            database_url="postgresql+psycopg://travelmind:travelmind@postgres:5432/travelmind",
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key="xK9#pL2$mQ7!vR4&zN8@wT5^yB1*cF6+",
            cors_origins="https://travelmind.example.com",
            database_url="sqlite:///./travelmind.db",
        )

    # 5. Valid hardened production configuration passes
    prod = Settings(
        _env_file=None,
        environment="production",
        jwt_secret_key="xK9#pL2$mQ7!vR4&zN8@wT5^yB1*cF6+",
        cors_origins="https://travelmind.example.com, https://app.travelmind.example.com",
        database_url="postgresql+psycopg://tm_prod_user:StrongPass_1234@postgres:5432/travelmind",
    )
    assert prod.is_production is True
    assert prod.cors_origin_list == ["https://travelmind.example.com", "https://app.travelmind.example.com"]


def test_origin_verify_and_security_headers(client, monkeypatch):
    # Without ORIGIN_VERIFY_SECRET, /api/* works normally and includes security headers
    res_health = client.get("/health")
    assert res_health.status_code == 200
    assert res_health.headers.get("x-content-type-options") == "nosniff"
    assert res_health.headers.get("x-frame-options") == "DENY"
    assert res_health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    # With ORIGIN_VERIFY_SECRET set, direct /api/* requests without matching X-Origin-Verify fail 403
    monkeypatch.setenv("ORIGIN_VERIFY_SECRET", "cf-origin-shared-secret-value-1234")
    from app.config import get_settings
    get_settings.cache_clear()
    try:
        assert client.get("/api/trips").status_code == 403
        assert client.get("/api/trips", headers={"X-Origin-Verify": "wrong"}).status_code == 403
        # Valid X-Origin-Verify reaches normal auth check (401 without JWT)
        assert client.get("/api/trips", headers={"X-Origin-Verify": "cf-origin-shared-secret-value-1234"}).status_code == 401
        # /health and /ready remain accessible locally for container healthchecks
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
    finally:
        monkeypatch.delenv("ORIGIN_VERIFY_SECRET", raising=False)
        get_settings.cache_clear()
