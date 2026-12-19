"""v2 features: trip status, verified locations, invitations, favorites, packing checklist

Revision ID: 002_v2_features
Revises: 001_initial
Create Date: 2026-12-15
"""
from alembic import op
import sqlalchemy as sa


revision = "002_v2_features"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("trips") as batch_op:
        batch_op.add_column(sa.Column("status", sa.String(length=30), nullable=False, server_default="active"))

    with op.batch_alter_table("itinerary_items") as batch_op:
        batch_op.add_column(sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("is_verified_location", sa.Boolean(), nullable=False, server_default=sa.false()))

    with op.batch_alter_table("group_members") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Integer(), nullable=True))

    op.create_table(
        "trip_invitations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trip_id", sa.Integer(), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invited_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invitee_email", sa.String(length=255), nullable=False),
        sa.Column("invitee_name", sa.String(length=120), nullable=False),
        sa.Column("token", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("email_sent", sa.Boolean(), nullable=False),
        sa.Column("email_status_message", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_trip_invitations_trip_id", "trip_invitations", ["trip_id"])
    op.create_index("ix_trip_invitations_token", "trip_invitations", ["token"], unique=True)

    op.create_table(
        "favorite_places",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trip_id", sa.Integer(), sa.ForeignKey("trips.id", ondelete="SET NULL"), nullable=True),
        sa.Column("place_type", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column("website", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_favorite_places_user_id", "favorite_places", ["user_id"])

    op.create_table(
        "packing_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trip_id", sa.Integer(), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_name", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("packed", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_packing_items_trip_id", "packing_items", ["trip_id"])


def downgrade() -> None:
    op.drop_table("packing_items")
    op.drop_table("favorite_places")
    op.drop_table("trip_invitations")
    with op.batch_alter_table("group_members") as batch_op:
        batch_op.drop_column("user_id")
    with op.batch_alter_table("itinerary_items") as batch_op:
        batch_op.drop_column("is_verified_location")
        batch_op.drop_column("sort_order")
    with op.batch_alter_table("trips") as batch_op:
        batch_op.drop_column("status")
