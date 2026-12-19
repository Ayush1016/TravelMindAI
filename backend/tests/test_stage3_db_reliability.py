import threading
import time
import pytest
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.database import build_engine_kwargs, get_db, normalize_database_url
from app.main import app


def test_health_liveness_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body.keys()) == {"status", "ai_mode", "flights_mode", "weather_mode"}


def test_ready_endpoint_executes_select_1_and_returns_200(client):
    executed_sql: list[str] = []

    class TrackingSession:
        def execute(self, stmt):
            executed_sql.append(str(stmt))
            return 1

    app.dependency_overrides[get_db] = lambda: TrackingSession()
    try:
        resp = client.get("/ready")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ready", "database": "ok"}
        assert any("SELECT 1" in s.upper() for s in executed_sql)
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_ready_endpoint_returns_503_without_leaking_secrets_on_db_failure(client):
    class BrokenSession:
        def execute(self, _stmt):
            raise OperationalError(
                "SELECT 1",
                {},
                Exception("FATAL: password authentication failed for user secret_pg_user at 10.0.0.99"),
            )

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        resp = client.get("/ready")
        assert resp.status_code == 503
        assert resp.json() == {"status": "unavailable", "database": "unavailable"}
        raw = resp.text
        assert "secret_pg_user" not in raw
        assert "10.0.0.99" not in raw
        assert "password" not in raw
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_postgres_url_normalization_and_engine_kwargs():
    assert normalize_database_url("postgres://u:p@db:5432/app") == "postgresql+psycopg://u:p@db:5432/app"
    assert normalize_database_url("postgresql://u:p@db:5432/app") == "postgresql+psycopg://u:p@db:5432/app"
    assert normalize_database_url("postgresql+psycopg://u:p@db:5432/app") == "postgresql+psycopg://u:p@db:5432/app"
    assert normalize_database_url("sqlite:///./travelmind.db") == "sqlite:///./travelmind.db"

    s_pg = Settings(
        _env_file=None,
        jwt_secret_key="xK9#pL2$mQ7!vR4&zN8@wT5^yB1*cF6+",
        db_pool_size=7,
        db_max_overflow=14,
        db_pool_recycle=900,
        db_pool_timeout=20,
        db_connect_timeout=6,
        db_ssl_mode="require",
    )
    pg_kwargs = build_engine_kwargs("postgres://u:p@rds.internal:5432/travelmind", s_pg)
    assert pg_kwargs == {
        "pool_pre_ping": True,
        "pool_size": 7,
        "max_overflow": 14,
        "pool_recycle": 900,
        "pool_timeout": 20,
        "connect_args": {"connect_timeout": 6, "sslmode": "require"},
    }

    # Existing sslmode query param must not be overridden
    pg_qs_kwargs = build_engine_kwargs("postgresql+psycopg://u:p@rds:5432/db?sslmode=verify-full", s_pg)
    assert pg_qs_kwargs["connect_args"] == {"connect_timeout": 6}

    # SQLite must not receive unsupported pool_size / connect_timeout / sslmode options
    sqlite_kwargs = build_engine_kwargs("sqlite:///./travelmind.db", s_pg)
    assert sqlite_kwargs == {
        "pool_pre_ping": True,
        "connect_args": {"check_same_thread": False},
    }


def test_get_db_session_lifecycle_rollback_and_close(monkeypatch):
    events: list[str] = []

    class DummySession:
        def rollback(self):
            events.append("rollback")

        def close(self):
            events.append("close")

    monkeypatch.setattr("app.database.SessionLocal", lambda: DummySession())

    gen_ok = get_db()
    sess = next(gen_ok)
    assert isinstance(sess, DummySession)
    with pytest.raises(StopIteration):
        next(gen_ok)
    assert events == ["close"]

    events.clear()
    gen_err = get_db()
    next(gen_err)
    with pytest.raises(RuntimeError, match="boom"):
        gen_err.throw(RuntimeError("boom"))
    assert events == ["rollback", "close"]


@pytest.mark.asyncio
async def test_async_endpoints_offload_blocking_db_work_off_event_loop(monkeypatch):
    import asyncio
    from app.routers import trips as trips_router
    from app.schemas import TripCreateRequest
    from app.models import User

    loop_thread_id = threading.get_ident()
    seen_thread_ids: list[int] = []

    async def fake_graph(_state):
        return {"plan": {"summary": "Test trip summary", "items": []}, "weather_data": {}, "data_source": "mock"}

    def slow_db_persist(_db, _user, _payload, _result):
        seen_thread_ids.append(threading.get_ident())
        time.sleep(0.05)
        return {
            "id": 1,
            "user_id": 1,
            "title": "A to B",
            "origin": "A",
            "destination": "B",
            "start_date": "2027-01-01",
            "end_date": "2027-01-02",
            "budget": 500.0,
            "currency": "USD",
            "interests": "",
            "status": "active",
            "data_source": "mock",
            "summary": "Test trip summary",
            "weather_snapshot": "{}",
            "created_at": "2027-01-01T00:00:00Z",
            "itinerary_items": [],
            "expenses": [],
            "group_members": [],
            "invitations": [],
            "packing_items": [],
        }

    monkeypatch.setattr(trips_router.travel_graph, "ainvoke", fake_graph)
    monkeypatch.setattr(trips_router, "_persist_new_trip", slow_db_persist)

    ticks = 0

    async def ticker():
        nonlocal ticks
        for _ in range(4):
            await asyncio.sleep(0.01)
            ticks += 1

    payload = TripCreateRequest(
        origin="Delhi",
        destination="Jaipur",
        start_date="2027-01-10",
        end_date="2027-01-12",
        budget=500.0,
    )
    user = User(id=1, email="async@example.com", full_name="Async", hashed_password="x")

    res, _ = await asyncio.gather(
        trips_router.plan_trip(payload, db=None, current_user=user),
        ticker(),
    )
    assert res["id"] == 1
    assert seen_thread_ids and seen_thread_ids[0] != loop_thread_id
    assert ticks >= 2
