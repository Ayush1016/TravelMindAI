"""v3 real places metadata fields on itinerary_items

Revision ID: 003_real_places_fields
Revises: 002_v2_features
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa


revision = "003_real_places_fields"
down_revision = "002_v2_features"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("itinerary_items") as batch_op:
        batch_op.add_column(sa.Column("address", sa.String(length=300), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("opening_hours", sa.String(length=120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("estimated_duration_mins", sa.Integer(), nullable=False, server_default="60"))
        batch_op.add_column(sa.Column("best_time", sa.String(length=40), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("travel_time_mins", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider_id", sa.String(length=120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("source", sa.String(length=60), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("itinerary_items") as batch_op:
        batch_op.drop_column("source")
        batch_op.drop_column("provider_id")
        batch_op.drop_column("travel_time_mins")
        batch_op.drop_column("best_time")
        batch_op.drop_column("estimated_duration_mins")
        batch_op.drop_column("opening_hours")
        batch_op.drop_column("description")
        batch_op.drop_column("address")
