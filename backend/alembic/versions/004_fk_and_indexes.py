"""add group_members.user_id FK and missing secondary indexes

Revision ID: 004_fk_and_indexes
Revises: 003_real_places_fields
Create Date: 2026-12-20
"""
from alembic import context, op
import sqlalchemy as sa


revision = "004_fk_and_indexes"
down_revision = "003_real_places_fields"
branch_labels = None
depends_on = None

FK_NAME = "fk_group_members_user_id_users"
MISSING_INDEXES = [
    ("ix_group_members_user_id", "group_members", ["user_id"]),
    ("ix_trip_invitations_invited_by_user_id", "trip_invitations", ["invited_by_user_id"]),
    ("ix_trip_invitations_invitee_email", "trip_invitations", ["invitee_email"]),
    ("ix_favorite_places_trip_id", "favorite_places", ["trip_id"]),
    ("ix_bookings_trip_id", "bookings", ["trip_id"]),
]


def _has_user_fk(inspector: sa.Inspector) -> bool:
    for fk in inspector.get_foreign_keys("group_members"):
        if fk.get("name") == FK_NAME:
            return True
        if fk.get("constrained_columns") == ["user_id"] and fk.get("referred_table") == "users":
            return True
    return False


def _index_exists(inspector: sa.Inspector, table_name: str, index_name: str, columns: list[str]) -> bool:
    for idx in inspector.get_indexes(table_name):
        if idx.get("name") == index_name or idx.get("column_names") == columns:
            return True
    return False


def upgrade() -> None:
    if context.is_offline_mode():
        with op.batch_alter_table("group_members") as batch_op:
            batch_op.create_foreign_key(
                FK_NAME,
                "users",
                ["user_id"],
                ["id"],
                ondelete="SET NULL",
            )
        for index_name, table_name, columns in MISSING_INDEXES:
            op.create_index(index_name, table_name, columns)
        return

    bind = op.get_bind()
    orphan_rows = bind.execute(
        sa.text(
            "SELECT gm.id, gm.trip_id, gm.user_id "
            "FROM group_members gm "
            "LEFT JOIN users u ON gm.user_id = u.id "
            "WHERE gm.user_id IS NOT NULL AND u.id IS NULL"
        )
    ).fetchall()
    if orphan_rows:
        sample = ", ".join(f"(id={r[0]}, trip_id={r[1]}, user_id={r[2]})" for r in orphan_rows[:10])
        raise RuntimeError(
            f"Cannot add {FK_NAME}: detected {len(orphan_rows)} orphan group_members row(s) "
            f"referencing missing users: {sample}. Resolve these records before upgrading."
        )

    inspector = sa.inspect(bind)
    if not _has_user_fk(inspector):
        with op.batch_alter_table("group_members") as batch_op:
            batch_op.create_foreign_key(
                FK_NAME,
                "users",
                ["user_id"],
                ["id"],
                ondelete="SET NULL",
            )

    # Re-inspect after potential SQLite batch table recreation
    inspector = sa.inspect(bind)
    for index_name, table_name, columns in MISSING_INDEXES:
        if not _index_exists(inspector, table_name, index_name, columns):
            op.create_index(index_name, table_name, columns)


def downgrade() -> None:
    if context.is_offline_mode():
        for index_name, table_name, _ in reversed(MISSING_INDEXES):
            op.drop_index(index_name, table_name=table_name)
        with op.batch_alter_table("group_members") as batch_op:
            batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)

    for index_name, table_name, _ in reversed(MISSING_INDEXES):
        existing_names = {idx.get("name") for idx in inspector.get_indexes(table_name)}
        if index_name in existing_names:
            op.drop_index(index_name, table_name=table_name)

    inspector = sa.inspect(bind)
    fk_names = [
        fk.get("name")
        for fk in inspector.get_foreign_keys("group_members")
        if fk.get("name") == FK_NAME
        or (fk.get("constrained_columns") == ["user_id"] and fk.get("referred_table") == "users")
    ]
    for fk_name in fk_names:
        if fk_name:
            with op.batch_alter_table("group_members") as batch_op:
                batch_op.drop_constraint(fk_name, type_="foreignkey")
