"""Initial hotels schema: hotels, room types, nightly inventory, room holds.

Revision ID: 0001
Revises:
Create Date: 2026-11-17
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hotels",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("city", sa.String(64), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("nearest_airport", sa.String(3), nullable=False),
        sa.Column("stars", sa.SmallInteger, nullable=False),
        sa.Column("rating", sa.Numeric(2, 1), nullable=False),
        sa.Column("address", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("amenities", JSONB, nullable=False),
    )
    op.create_index("ix_hotels_city", "hotels", ["city"])

    op.create_table(
        "room_types",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("hotel_id", sa.Integer, sa.ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("bed", sa.String(32), nullable=False),
        sa.Column("capacity", sa.SmallInteger, nullable=False),
        sa.Column("base_price", sa.Numeric(10, 2), nullable=False),
    )
    op.create_index("ix_room_types_hotel_id", "room_types", ["hotel_id"])

    op.create_table(
        "room_inventory",
        sa.Column("room_type_id", sa.Integer, sa.ForeignKey("room_types.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("night", sa.Date, primary_key=True),
        sa.Column("rooms_total", sa.Integer, nullable=False),
        sa.Column("rooms_available", sa.Integer, nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.CheckConstraint("rooms_available >= 0 AND rooms_available <= rooms_total", name="ck_room_inventory_rooms"),
    )

    op.create_table(
        "room_holds",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("room_type_id", sa.Integer, sa.ForeignKey("room_types.id"), nullable=False),
        sa.Column("checkin", sa.Date, nullable=False),
        sa.Column("checkout", sa.Date, nullable=False),
        sa.Column("rooms", sa.Integer, nullable=False),
        sa.Column("total_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_room_holds_room_type_id", "room_holds", ["room_type_id"])


def downgrade() -> None:
    op.drop_table("room_holds")
    op.drop_table("room_inventory")
    op.drop_table("room_types")
    op.drop_table("hotels")
