"""Loads generated hotels and room inventory using Postgres COPY."""

import json
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine

from app.models import Hotel
from app.seed.generator import CITIES, generate_hotels, generate_inventory

logger = logging.getLogger("hotels.seed")

TABLES = ("room_holds", "room_inventory", "room_types", "hotels")


def is_seeded(engine: Engine) -> bool:
    with engine.connect() as conn:
        return (conn.scalar(select(func.count()).select_from(Hotel)) or 0) > 0


def truncate(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))


def seed(engine: Engine, *, days: int, random_seed: int) -> None:
    started = time.perf_counter()
    hotels = generate_hotels(random_seed)
    start_date = datetime.now(UTC).date()
    inventory_rows = 0

    with engine.begin() as conn:
        cursor = conn.connection.driver_connection.cursor()

        with cursor.copy(
            "COPY hotels (id, name, city, country, nearest_airport, stars, rating, address, description, amenities) FROM STDIN"
        ) as copy:
            for hotel in hotels:
                copy.write_row((*hotel.row[:-1], json.dumps(hotel.row[-1])))

        with cursor.copy("COPY room_types (id, hotel_id, name, bed, capacity, base_price) FROM STDIN") as copy:
            for hotel in hotels:
                for room_type in hotel.room_types:
                    copy.write_row(room_type[:-1])

        with cursor.copy("COPY room_inventory (room_type_id, night, rooms_total, rooms_available, price) FROM STDIN") as copy:
            for row in generate_inventory(hotels, start_date, days, random_seed):
                copy.write_row(row)
                inventory_rows += 1

        cursor.execute("SELECT setval(pg_get_serial_sequence('hotels', 'id'), (SELECT max(id) FROM hotels))")
        cursor.execute("SELECT setval(pg_get_serial_sequence('room_types', 'id'), (SELECT max(id) FROM room_types))")
        cursor.execute("ANALYZE")

    logger.info(
        "Seeded hotels",
        extra={
            "fields": {
                "cities": len(CITIES),
                "hotels": len(hotels),
                "room_types": sum(len(h.room_types) for h in hotels),
                "inventory_nights": inventory_rows,
                "days": days,
                "seconds": round(time.perf_counter() - started, 1),
            }
        },
    )
