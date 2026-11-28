"""Initial flights schema: airports, airlines, flights, fares, seat holds.

Revision ID: 0001
Revises:
Create Date: 2026-11-17
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "airports",
        sa.Column("iata", sa.String(3), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("city", sa.String(64), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("latitude", sa.Float, nullable=False),
        sa.Column("longitude", sa.Float, nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.create_index("ix_airports_city", "airports", ["city"])

    op.create_table(
        "airlines",
        sa.Column("iata", sa.String(2), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
    )

    op.create_table(
        "flights",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("flight_number", sa.String(8), nullable=False),
        sa.Column("airline_iata", sa.String(2), sa.ForeignKey("airlines.iata"), nullable=False),
        sa.Column("origin_iata", sa.String(3), sa.ForeignKey("airports.iata"), nullable=False),
        sa.Column("destination_iata", sa.String(3), sa.ForeignKey("airports.iata"), nullable=False),
        sa.Column("departure_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("arrival_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer, nullable=False),
        sa.Column("distance_km", sa.Integer, nullable=False),
        sa.Column("aircraft", sa.String(32), nullable=False),
    )
    op.create_index("ix_flights_route_departure", "flights", ["origin_iata", "destination_iata", "departure_at"])

    op.create_table(
        "flight_fares",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("flight_id", sa.BigInteger, sa.ForeignKey("flights.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fare_class", sa.String(20), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("seats_total", sa.Integer, nullable=False),
        sa.Column("seats_available", sa.Integer, nullable=False),
        sa.UniqueConstraint("flight_id", "fare_class", name="uq_flight_fares_flight_class"),
        sa.CheckConstraint("seats_available >= 0 AND seats_available <= seats_total", name="ck_flight_fares_seats"),
    )

    op.create_table(
        "seat_holds",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("flight_id", sa.BigInteger, sa.ForeignKey("flights.id"), nullable=False),
        sa.Column("fare_class", sa.String(20), nullable=False),
        sa.Column("seats", sa.Integer, nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_seat_holds_flight_id", "seat_holds", ["flight_id"])


def downgrade() -> None:
    op.drop_table("seat_holds")
    op.drop_table("flight_fares")
    op.drop_table("flights")
    op.drop_table("airlines")
    op.drop_table("airports")
