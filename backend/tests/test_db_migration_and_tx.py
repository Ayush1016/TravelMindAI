from datetime import datetime, timedelta, timezone
import io
import os
import sys
import tempfile
from pathlib import Path
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Settings
from app.database import Base, build_engine_kwargs, get_db, normalize_database_url
from app.main import app
from app.models import (
    Booking,
    Expense,
    ExtractedDocument,
    FavoritePlace,
    GroupMember,
    ItineraryItem,
    PackingItem,
    Trip,
    TripInvitation,
    User,
)
from scripts.migrate_sqlite_to_postgres import migrate_data

BACKEND_DIR = Path(__file__).resolve().parents[1]
EXPECTED_TABLES = {
    "users",
    "trips",
    "itinerary_items",
    "group_members",
    "trip_invitations",
    "favorite_places",
    "packing_items",
    "expenses",
    "bookings",
    "extracted_documents",
}
EXPECTED_004_INDEXES = {
    "group_members": "ix_group_members_user_id",
    "trip_invitations": "ix_trip_invitations_invited_by_user_id",
    "favorite_places": "ix_favorite_places_trip_id",
    "bookings": "ix_bookings_trip_id",
}


def _make_alembic_config(db_url: str, stdout: io.StringIO | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"), stdout=stdout or sys.stdout)
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))
    return cfg


def test_database_transaction_rollback_and_migration_integrity():
    with tempfile.TemporaryDirectory() as tmp:
        src_path = Path(tmp) / "src.db"
        dst_path = Path(tmp) / "dst.db"
        dirty_path = Path(tmp) / "dirty.db"
        src_url = f"sqlite:///{src_path.as_posix()}"
        dst_url = f"sqlite:///{dst_path.as_posix()}"
        dirty_url = f"sqlite:///{dirty_path.as_posix()}"

        src_engine = create_engine(src_url)
        Base.metadata.create_all(bind=src_engine)
        SrcSession = sessionmaker(bind=src_engine)

        with SrcSession() as db:
            u = User(id=10, email="pg@example.com", full_name="PG User", hashed_password="x")
            db.add(u)
            t = Trip(
                id=20,
                user_id=10,
                title="Patna to Paris",
                origin="Patna",
                destination="Paris",
                start_date="2026-12-25",
                end_date="2026-12-27",
                budget=1200.0,
            )
            db.add(t)
            db.add(ItineraryItem(id=30, trip_id=20, day_number=1, time_slot="Morning", title="Louvre", location_name="Louvre"))
            db.add(Expense(id=40, trip_id=20, title="Dinner", amount=50.0))
            db.add(Booking(id=50, user_id=10, trip_id=20, booking_type="flight", provider="Duffel", title="PAT->CDG", price=400.0))
            db.commit()

            # Verify rollback leaves DB clean
            db.add(User(id=99, email="rollback@example.com", full_name="Rollback", hashed_password="x"))
            db.rollback()
            assert db.get(User, 99) is None

        src_engine.dispose()

        counts = migrate_data(src_url, dst_url)
        assert counts["users"] == (1, 1)
        assert counts["trips"] == (1, 1)
        assert counts["itinerary_items"] == (1, 1)
        assert counts["expenses"] == (1, 1)
        assert counts["bookings"] == (1, 1)

        # Target DB must now be stamped at Alembic head
        dst_engine = create_engine(dst_url)
        with dst_engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "004_fk_and_indexes"
        dst_engine.dispose()

        # Idempotent second run must not duplicate rows
        counts2 = migrate_data(src_url, dst_url)
        assert counts2["trips"] == (1, 1)

        # Dirty DB with existing app tables but no alembic_version must be rejected
        dirty_engine = create_engine(dirty_url)
        Base.metadata.create_all(bind=dirty_engine)
        dirty_engine.dispose()
        with pytest.raises(RuntimeError, match="without an 'alembic_version' table"):
            migrate_data(src_url, dirty_url)


def test_alembic_migrations_001_to_004_upgrade_downgrade_fk_and_orphans():
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "alembic_test.db"
        db_url = f"sqlite:///{db_path.as_posix()}"
        cfg = _make_alembic_config(db_url)

        # Step through 001 -> 003 -> 004
        command.upgrade(cfg, "003_real_places_fields")
        command.upgrade(cfg, "004_fk_and_indexes")
        # Re-running upgrade head must be a safe no-op
        command.upgrade(cfg, "head")

        engine = create_engine(db_url)
        try:
            with engine.connect() as conn:
                insp = inspect(conn)
                assert EXPECTED_TABLES.issubset(set(insp.get_table_names()))
                for table, idx_name in EXPECTED_004_INDEXES.items():
                    names = {i["name"] for i in insp.get_indexes(table)}
                    assert idx_name in names
                inv_names = {i["name"] for i in insp.get_indexes("trip_invitations")}
                assert "ix_trip_invitations_invited_by_user_id" in inv_names
                assert "ix_trip_invitations_invitee_email" in inv_names

                fks = insp.get_foreign_keys("group_members")
                user_fk = [fk for fk in fks if fk["constrained_columns"] == ["user_id"]]
                assert len(user_fk) == 1
                assert user_fk[0]["referred_table"] == "users"
                assert user_fk[0]["options"].get("ondelete") == "SET NULL"

                # Verify ON DELETE SET NULL on SQLite with foreign_keys=ON
                conn.execute(text("PRAGMA foreign_keys=ON"))
                conn.execute(text("INSERT INTO users (id, email, full_name, hashed_password) VALUES (1, 'owner@example.com', 'Owner', 'x')"))
                conn.execute(text("INSERT INTO users (id, email, full_name, hashed_password) VALUES (2, 'guest@example.com', 'Guest', 'x')"))
                conn.execute(text("INSERT INTO trips (id, user_id, title, origin, destination, start_date, end_date, budget, currency, interests, data_source, summary, weather_snapshot, status) VALUES (10, 1, 'T', 'A', 'B', '2026-12-25', '2026-12-26', 100.0, 'USD', '', 'demo', '', '{}', 'active')"))
                conn.execute(text("INSERT INTO group_members (id, trip_id, user_id, name, email, share_weight) VALUES (100, 10, 2, 'Guest', 'guest@example.com', 1.0)"))
                conn.execute(text("INSERT INTO group_members (id, trip_id, user_id, name, email, share_weight) VALUES (101, 10, NULL, 'Unregistered', '', 1.0)"))
                conn.execute(text("DELETE FROM users WHERE id = 2"))
                assert conn.execute(text("SELECT user_id FROM group_members WHERE id = 100")).scalar_one() is None
                assert conn.execute(text("SELECT user_id FROM group_members WHERE id = 101")).scalar_one() is None
                conn.execute(text("DELETE FROM trips WHERE id = 10"))
                conn.execute(text("DELETE FROM users WHERE id = 1"))
                conn.commit()

            # Downgrade 004 -> 003 and verify orphan detection halts cleanly without deleting data
            command.downgrade(cfg, "003_real_places_fields")
            with engine.connect() as conn:
                insp = inspect(conn)
                fks = [fk for fk in insp.get_foreign_keys("group_members") if fk["constrained_columns"] == ["user_id"]]
                assert fks == []
                conn.execute(text("INSERT INTO users (id, email, full_name, hashed_password) VALUES (1, 'owner@example.com', 'Owner', 'x')"))
                conn.execute(text("INSERT INTO trips (id, user_id, title, origin, destination, start_date, end_date, budget, currency, interests, data_source, summary, weather_snapshot, status) VALUES (10, 1, 'T', 'A', 'B', '2026-12-25', '2026-12-26', 100.0, 'USD', '', 'demo', '', '{}', 'active')"))
                conn.execute(text("INSERT INTO group_members (id, trip_id, user_id, name, email, share_weight) VALUES (102, 10, 99999, 'Orphan', '', 1.0)"))
                conn.commit()

            with pytest.raises(RuntimeError, match="orphan group_members"):
                command.upgrade(cfg, "004_fk_and_indexes")

            with engine.connect() as conn:
                # Orphan row must NOT have been silently deleted
                assert conn.execute(text("SELECT COUNT(*) FROM group_members WHERE id = 102")).scalar_one() == 1
                conn.execute(text("UPDATE group_members SET user_id = NULL WHERE id = 102"))
                conn.commit()

            command.upgrade(cfg, "004_fk_and_indexes")
        finally:
            engine.dispose()


def test_alembic_offline_postgres_ddl_sql(capsys):
    cfg = _make_alembic_config("postgresql+psycopg://audit_user:audit_pass@localhost:5432/audit_db")
    command.upgrade(cfg, "head", sql=True)
    ddl = capsys.readouterr().out
    assert "ADD CONSTRAINT fk_group_members_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL" in ddl
    assert "CREATE INDEX ix_group_members_user_id ON group_members (user_id)" in ddl
    assert "CREATE INDEX ix_trip_invitations_invited_by_user_id ON trip_invitations (invited_by_user_id)" in ddl
    assert "CREATE INDEX ix_trip_invitations_invitee_email ON trip_invitations (invitee_email)" in ddl
    assert "CREATE INDEX ix_favorite_places_trip_id ON favorite_places (trip_id)" in ddl
    assert "CREATE INDEX ix_bookings_trip_id ON bookings (trip_id)" in ddl


def test_postgresql_disposable_db_migrations_and_sequences():
    """Live PostgreSQL integration test using ONLY an explicit disposable TEST_POSTGRES_URL."""
    pg_url = os.environ.get("TEST_POSTGRES_URL", "").strip()
    if not pg_url:
        pytest.skip("TEST_POSTGRES_URL not set; live PostgreSQL integration execution pending.")
    if pg_url == os.environ.get("DATABASE_URL", "").strip():
        pytest.fail("Refusing to run destructive test assertions against DATABASE_URL; use disposable TEST_POSTGRES_URL.")

    pg_engine = create_engine(pg_url)
    try:
        # Reset clean disposable public schema on TEST_POSTGRES_URL only
        with pg_engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

        cfg = _make_alembic_config(pg_url)
        script = ScriptDirectory.from_config(cfg)
        assert script.get_heads() == ["004_fk_and_indexes"]

        command.upgrade(cfg, "001_initial")
        command.upgrade(cfg, "002_v2_features")
        command.upgrade(cfg, "003_real_places_fields")
        command.upgrade(cfg, "004_fk_and_indexes")
        # Duplicate migration prevention
        command.upgrade(cfg, "head")

        with pg_engine.connect() as conn:
            rev = MigrationContext.configure(conn).get_current_revision()
            assert rev == "004_fk_and_indexes"
            insp = inspect(conn)
            assert EXPECTED_TABLES.issubset(set(insp.get_table_names()))
            for model_cls in (User, Trip, ItineraryItem, GroupMember, TripInvitation, FavoritePlace, PackingItem, Expense, Booking, ExtractedDocument):
                db_cols = {c["name"] for c in insp.get_columns(model_cls.__tablename__)}
                model_cols = {c.name for c in model_cls.__table__.columns}
                assert model_cols == db_cols

            for table, idx_name in EXPECTED_004_INDEXES.items():
                idx_names = [i["name"] for i in insp.get_indexes(table)]
                assert idx_name in idx_names
                assert len(idx_names) == len(set(idx_names))
            inv_names = [i["name"] for i in insp.get_indexes("trip_invitations")]
            assert "ix_trip_invitations_invited_by_user_id" in inv_names
            assert "ix_trip_invitations_invitee_email" in inv_names
            assert len(inv_names) == len(set(inv_names))

            fks = [fk for fk in insp.get_foreign_keys("group_members") if fk["constrained_columns"] == ["user_id"]]
            assert len(fks) == 1
            assert fks[0]["referred_table"] == "users"
            assert fks[0]["options"].get("ondelete") == "SET NULL"

            # Task 7: Compare SQLAlchemy metadata vs migrated PostgreSQL schema
            mc = MigrationContext.configure(conn, opts={"compare_type": True, "compare_server_default": False})
            diffs = compare_metadata(mc, Base.metadata)
            unexpected_diffs = [
                d
                for d in diffs
                if not (
                    (isinstance(d, tuple) and d[0] == "add_index" and d[1].name.endswith("_id") and list(d[1].columns.keys()) == ["id"])
                    or (isinstance(d, list) and len(d) == 1 and d[0][0] == "modify_nullable" and d[0][3] == "created_at")
                )
            ]
            assert unexpected_diffs == [], f"Unexpected metadata diffs on PostgreSQL: {unexpected_diffs}"

        # Downgrade 004 -> 003, verify orphan detection does NOT delete rows, then upgrade back
        command.downgrade(cfg, "003_real_places_fields")
        with pg_engine.begin() as conn:
            conn.execute(text("INSERT INTO users (id, email, full_name, hashed_password) VALUES (1, 'o@example.com', 'O', 'x')"))
            conn.execute(text("INSERT INTO trips (id, user_id, title, origin, destination, start_date, end_date, budget, currency, interests, data_source, summary, weather_snapshot, status) VALUES (10, 1, 'T', 'A', 'B', '2026-12-25', '2026-12-26', 100.0, 'USD', '', 'demo', '', '{}', 'active')"))
            conn.execute(text("INSERT INTO group_members (id, trip_id, user_id, name, email, share_weight) VALUES (100, 10, 1, 'Valid', 'o@example.com', 1.0)"))
            conn.execute(text("INSERT INTO group_members (id, trip_id, user_id, name, email, share_weight) VALUES (101, 10, NULL, 'NullUser', '', 1.0)"))
            conn.execute(text("INSERT INTO group_members (id, trip_id, user_id, name, email, share_weight) VALUES (102, 10, 999999, 'Orphan', '', 1.0)"))

        with pytest.raises(RuntimeError, match="orphan group_members"):
            command.upgrade(cfg, "004_fk_and_indexes")

        with pg_engine.begin() as conn:
            # Verify existing rows (including orphan) were NOT silently deleted
            assert conn.execute(text("SELECT COUNT(*) FROM group_members")).scalar_one() == 3
            conn.execute(text("UPDATE group_members SET user_id = NULL WHERE id = 102"))

        command.upgrade(cfg, "004_fk_and_indexes")

        # Verify SQLite-to-PostgreSQL migration across all 10 tables + sequence handling
        with pg_engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

        with tempfile.TemporaryDirectory() as tmp:
            src_path = Path(tmp) / "src_pg.db"
            src_url = f"sqlite:///{src_path.as_posix()}"
            src_engine = create_engine(src_url)
            Base.metadata.create_all(bind=src_engine)
            SrcSession = sessionmaker(bind=src_engine)
            with SrcSession() as db:
                db.add(User(id=10, email="pg1@example.com", full_name="PG1", hashed_password="x"))
                db.add(User(id=11, email="pg2@example.com", full_name="PG2", hashed_password="x"))
                db.add(Trip(id=20, user_id=10, title="T", origin="A", destination="B", start_date="2026-12-25", end_date="2026-12-26", budget=500.0))
                db.add(ItineraryItem(id=25, trip_id=20, day_number=1, time_slot="Morning", title="Palace", location_name="Palace"))
                db.add(GroupMember(id=30, trip_id=20, user_id=11, name="PG2", email="pg2@example.com"))
                db.add(TripInvitation(id=35, trip_id=20, invited_by_user_id=10, invitee_email="invite@example.com", invitee_name="Inv", token="tok-123", expires_at=datetime.now(timezone.utc) + timedelta(days=2)))
                db.add(FavoritePlace(id=40, user_id=10, trip_id=20, place_type="hotel", name="Hotel X"))
                db.add(PackingItem(id=45, trip_id=20, item_name="Passport", category="docs"))
                db.add(Expense(id=50, trip_id=20, title="Taxi", amount=25.0))
                db.add(Booking(id=55, user_id=10, trip_id=20, booking_type="hotel", provider="OSM", title="Hotel X", price=120.0))
                db.commit()
            src_engine.dispose()

            counts = migrate_data(src_url, pg_url)
            assert counts["users"] == (2, 2)
            assert counts["trips"] == (1, 1)
            assert counts["itinerary_items"] == (1, 1)
            assert counts["group_members"] == (1, 1)
            assert counts["trip_invitations"] == (1, 1)
            assert counts["favorite_places"] == (1, 1)
            assert counts["packing_items"] == (1, 1)
            assert counts["expenses"] == (1, 1)
            assert counts["bookings"] == (1, 1)
            assert counts["extracted_documents"] == (0, 0)

            # Verify sequence values and ON DELETE SET NULL on PostgreSQL
            with pg_engine.begin() as conn:
                new_user_id = conn.execute(
                    text("INSERT INTO users (email, full_name, hashed_password) VALUES ('next@example.com', 'Next', 'x') RETURNING id")
                ).scalar_one()
                assert new_user_id == 12
                # Empty table extracted_documents must start at id=1 (not 2)
                doc_id = conn.execute(
                    text("INSERT INTO extracted_documents (user_id, filename, doc_type, confirmation_code, passenger_or_guest, travel_date, total_amount, raw_text_preview, extracted_json) VALUES (:uid, 'a.pdf', 'ticket', '', '', '', '', '', '{}') RETURNING id"),
                    {"uid": new_user_id},
                ).scalar_one()
                assert doc_id == 1
                conn.execute(text("DELETE FROM users WHERE id = 11"))
                assert conn.execute(text("SELECT user_id FROM group_members WHERE id = 30")).scalar_one() is None

            # Also verify ExtractedDocument SQLite->PG migration + idempotent rerun
            src_engine2 = create_engine(src_url)
            SrcSession2 = sessionmaker(bind=src_engine2)
            with SrcSession2() as db2:
                db2.add(ExtractedDocument(id=77, user_id=10, filename="ticket.pdf", doc_type="flight_ticket", confirmation_code="PNR77"))
                db2.commit()
            src_engine2.dispose()

            counts2 = migrate_data(src_url, pg_url)
            assert counts2["users"] == (2, 3)
            assert counts2["extracted_documents"] == (1, 2)
    finally:
        pg_engine.dispose()


def test_postgresql_disposable_app_reliability_and_regression(monkeypatch):
    """End-to-end PostgreSQL transaction, pooling, recovery, /ready, and FastAPI regression suite."""
    pg_url = os.environ.get("TEST_POSTGRES_URL", "").strip()
    if not pg_url:
        pytest.skip("TEST_POSTGRES_URL not set; live PostgreSQL integration execution pending.")
    if pg_url == os.environ.get("DATABASE_URL", "").strip():
        pytest.fail("Refusing to run test suite against production DATABASE_URL.")

    import pymupdf as fitz

    normalized = normalize_database_url(pg_url)
    test_settings = Settings(
        _env_file=None,
        jwt_secret_key="test-suite-ephemeral-jwt-key-32-chars-minimum",
        db_pool_pre_ping=True,
        db_pool_size=3,
        db_max_overflow=2,
        db_pool_recycle=1800,
        db_pool_timeout=15,
        db_connect_timeout=5,
    )
    pg_engine = create_engine(normalized, **build_engine_kwargs(normalized, test_settings))
    PgSession = sessionmaker(autocommit=False, autoflush=False, bind=pg_engine)
    admin_engine = create_engine(normalized)

    try:
        with pg_engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        command.upgrade(_make_alembic_config(normalized), "head")

        # 1. Transactions, FK enforcement, rollback, and pool_pre_ping recovery
        with PgSession() as s:
            u = User(email="tx@example.com", full_name="TX User", hashed_password="x")
            s.add(u)
            s.commit()
            s.refresh(u)
            u.full_name = "TX Updated"
            s.commit()
            assert s.get(User, u.id).full_name == "TX Updated"

            # Rollback test
            s.add(User(email="tx_rb@example.com", full_name="RB", hashed_password="x"))
            s.rollback()
            assert s.query(User).filter(User.email == "tx_rb@example.com").first() is None

            # FK violation test
            s.add(Trip(user_id=999999, title="Bad", origin="A", destination="B", start_date="2027-01-01", end_date="2027-01-02", budget=100.0))
            with pytest.raises(IntegrityError):
                s.commit()
            s.rollback()

            # Force disconnect a pooled connection and verify pool_pre_ping recovers
            backend_pid = s.execute(text("SELECT pg_backend_pid()")).scalar_one()
        with admin_engine.begin() as aconn:
            aconn.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": backend_pid})
        with PgSession() as s2:
            assert s2.execute(text("SELECT 1")).scalar_one() == 1

        # 2. Full FastAPI regression tests backed by real PostgreSQL 16 (mocking external HTTP/AI APIs)
        async def fake_weather(city, start_date=None, end_date=None):
            return {"city": city, "data_label": "mocked", "source": "Open-Meteo", "last_updated": "now", "daily": [], "advisory": "Clear"}

        async def fake_places(dest):
            return {
                "destination": dest,
                "source": "openstreetmap_overpass",
                "places": [
                    {
                        "name": "Patna Museum",
                        "category": "sightseeing",
                        "description": "Historic museum",
                        "address": dest,
                        "latitude": 25.61,
                        "longitude": 85.13,
                        "opening_hours": "10:00-17:00",
                        "estimated_duration_mins": 90,
                        "best_time": "Morning",
                        "is_indoor": True,
                        "provider_id": "osm:way/1",
                        "source": "openstreetmap_overpass",
                    }
                ],
            }

        async def fake_route(o, d):
            return {"origin": o, "destination": d, "distance_km": 200, "duration_text": "4h", "source": "mock", "last_updated": "now"}

        monkeypatch.setattr("app.services.weather.fetch_weather", fake_weather)
        monkeypatch.setattr("app.agent.tools.fetch_weather", fake_weather)
        monkeypatch.setattr("app.agent.graph.fetch_real_places", fake_places)
        monkeypatch.setattr("app.agent.tools.compute_route", fake_route)

        def override_pg_db():
            db = PgSession()
            try:
                yield db
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_pg_db
        try:
            with TestClient(app) as client:
                assert client.get("/health").status_code == 200
                ready_resp = client.get("/ready")
                assert ready_resp.status_code == 200
                assert ready_resp.json() == {"status": "ready", "database": "ok"}

                r_a = client.post("/api/auth/register", json={"email": "pga@example.com", "full_name": "PG A", "password": "Password123!"})
                assert r_a.status_code == 201
                h_a = {"Authorization": f"Bearer {r_a.json()['access_token']}"}
                assert client.get("/api/auth/me", headers=h_a).status_code == 200

                r_b = client.post("/api/auth/register", json={"email": "pgb@example.com", "full_name": "PG B", "password": "Password123!"})
                assert r_b.status_code == 201
                h_b = {"Authorization": f"Bearer {r_b.json()['access_token']}"}

                # Trip persistence
                fut_start = (datetime.now(timezone.utc) + timedelta(days=5)).date().isoformat()
                fut_end = (datetime.now(timezone.utc) + timedelta(days=7)).date().isoformat()
                trip_resp = client.post(
                    "/api/trips/plan",
                    headers=h_a,
                    json={"origin": "Delhi", "destination": "Patna", "start_date": fut_start, "end_date": fut_end, "budget": 800.0, "currency": "USD", "interests": ["history"]},
                )
                assert trip_resp.status_code == 201
                trip_id = trip_resp.json()["id"]
                assert len(trip_resp.json()["itinerary_items"]) >= 1

                # Booking persistence
                b_resp = client.post(
                    "/api/bookings/request",
                    headers=h_a,
                    json={"trip_id": trip_id, "booking_type": "hotel", "provider": "OSM", "title": "Hotel Patna", "price": 120.0},
                )
                assert b_resp.status_code == 201
                assert client.post(f"/api/bookings/{b_resp.json()['id']}/approve", headers=h_a, json={"approved": True}).status_code == 200

                # Favorite persistence
                f_resp = client.post("/api/favorites", headers=h_a, json={"trip_id": trip_id, "place_type": "attraction", "name": "Patna Museum"})
                assert f_resp.status_code == 201
                assert len(client.get("/api/favorites", headers=h_a).json()) == 1

                # PDF document metadata persistence
                doc = fitz.open()
                page = doc.new_page()
                page.insert_text((72, 72), "Flight Confirmation Code: PNR9988\nPassenger: PG A\nTotal: USD 210.00")
                pdf_bytes = doc.tobytes()
                doc.close()
                d_resp = client.post("/api/documents/extract", headers=h_a, files={"file": ("ticket.pdf", pdf_bytes, "application/pdf")})
                assert d_resp.status_code == 201
                assert d_resp.json()["confirmation_code"] == "PNR9988"

                # User isolation on PostgreSQL
                assert client.get(f"/api/trips/{trip_id}", headers=h_b).status_code == 404
                assert client.get("/api/bookings", headers=h_b).json() == []
                assert client.get("/api/favorites", headers=h_b).json() == []
                assert client.get("/api/documents", headers=h_b).json() == []
        finally:
            app.dependency_overrides.clear()
    finally:
        pg_engine.dispose()
        admin_engine.dispose()
