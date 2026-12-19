"""Safely migrate TravelMind AI data from SQLite to PostgreSQL while preserving IDs and relationships."""
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app import models  # noqa: F401


BACKEND_DIR = Path(__file__).resolve().parents[1]

ORDERED_TABLES = [
    models.User,
    models.Trip,
    models.ItineraryItem,
    models.GroupMember,
    models.TripInvitation,
    models.FavoritePlace,
    models.PackingItem,
    models.Expense,
    models.Booking,
    models.ExtractedDocument,
]
ALLOWED_TABLE_NAMES = {m.__tablename__ for m in ORDERED_TABLES}


def backup_sqlite(sqlite_path: Path) -> Path:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = sqlite_path.with_name(f"{sqlite_path.name}.pre_pg_{ts}.bak")
    shutil.copy2(sqlite_path, backup_path)
    return backup_path


def ensure_alembic_schema(target_url: str) -> str | None:
    """Ensure target DB is initialized via Alembic without blindly stamping dirty schemas."""
    engine = create_engine(target_url)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            inspector = inspect(conn)
            existing_tables = set(inspector.get_table_names())
            has_alembic = "alembic_version" in existing_tables
            existing_app_tables = sorted(existing_tables & ALLOWED_TABLE_NAMES)
            current_rev = MigrationContext.configure(conn).get_current_revision() if has_alembic else None

            if existing_app_tables and not has_alembic:
                raise RuntimeError(
                    "Target database already contains application tables "
                    f"({', '.join(existing_app_tables)}) without an 'alembic_version' table. "
                    "Refusing to blindly stamp or overwrite existing schema; inspect and align Alembic manually."
                )
    finally:
        engine.dispose()

    alembic_ini = BACKEND_DIR / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", target_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return current_rev


def migrate_data(source_url: str, target_url: str) -> dict[str, tuple[int, int]]:
    if source_url == target_url:
        raise ValueError("Source and target database URLs must be different.")

    src_engine = create_engine(source_url)
    try:
        with src_engine.connect() as conn:
            src_tables = set(inspect(conn).get_table_names())
        missing_src = [m.__tablename__ for m in ORDERED_TABLES if m.__tablename__ not in src_tables]
        if missing_src:
            raise RuntimeError(
                f"Source database is missing expected table(s): {', '.join(missing_src)}"
            )

        ensure_alembic_schema(target_url)
        dst_engine = create_engine(target_url)
        try:
            counts: dict[str, tuple[int, int]] = {}
            with Session(src_engine) as src, Session(dst_engine) as dst:
                is_pg = dst_engine.dialect.name == "postgresql"
                for model_cls in ORDERED_TABLES:
                    tbl = model_cls.__tablename__
                    if tbl not in ALLOWED_TABLE_NAMES:
                        raise ValueError(f"Unexpected table name: {tbl}")

                    rows = src.scalars(select(model_cls)).all()
                    src_count = len(rows)
                    existing_ids = {
                        r[0] for r in dst.execute(text(f"SELECT id FROM {tbl}")).fetchall()
                    }
                    for row in rows:
                        data = {
                            col.key: getattr(row, col.key)
                            for col in inspect(model_cls).mapper.column_attrs
                        }
                        if data["id"] not in existing_ids:
                            dst.execute(model_cls.__table__.insert().values(**data))
                    dst.commit()

                    if is_pg:
                        max_id = dst.execute(text(f"SELECT MAX(id) FROM {tbl}")).scalar_one_or_none()
                        if max_id is None:
                            dst.execute(
                                text(f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), 1, false)")
                            )
                        else:
                            dst.execute(
                                text(
                                    f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), :max_id, true)"
                                ),
                                {"max_id": int(max_id)},
                            )
                        dst.commit()

                    dst_count = dst.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar_one()
                    counts[tbl] = (src_count, int(dst_count))
            return counts
        finally:
            dst_engine.dispose()
    finally:
        src_engine.dispose()


if __name__ == "__main__":
    sqlite_file = BACKEND_DIR / "travelmind.db"
    pg_url = os.environ.get("TARGET_DATABASE_URL") or os.environ.get("DATABASE_URL", "")
    if not pg_url or pg_url.startswith("sqlite"):
        raise SystemExit("Set TARGET_DATABASE_URL to your postgresql+psycopg://... connection string.")
    bak = backup_sqlite(sqlite_file)
    print(f"SQLite backed up to: {bak}")
    summary = migrate_data(f"sqlite:///{sqlite_file.as_posix()}", pg_url)
    for table, (s_cnt, d_cnt) in summary.items():
        print(f"  {table}: source={s_cnt}, target={d_cnt}")
