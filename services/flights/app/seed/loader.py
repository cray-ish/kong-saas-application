"""Loads reference data and the generated schedule using Postgres COPY (fast bulk insert)."""

import logging
import time
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine

from app.models import Airport
from app.seed.generator import build_schedule, generate_rows
from app.seed.reference_data import AIRLINES, AIRPORTS

logger = logging.getLogger("flights.seed")

TABLES = ("seat_holds", "flight_fares", "flights", "airlines", "airports")


def is_seeded(engine: Engine) -> bool:
    with engine.connect() as conn:
        return (conn.scalar(select(func.count()).select_from(Airport)) or 0) > 0


def truncate(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))


def seed(engine: Engine, *, days: int, random_seed: int) -> None:
    started = time.perf_counter()
    services = build_schedule(random_seed)
    start_date = datetime.now(UTC).date()

    with engine.begin() as conn:
        cursor = conn.connection.driver_connection.cursor()  # psycopg cursor, same transaction

        with cursor.copy("COPY airports (iata, name, city, country, latitude, longitude, timezone) FROM STDIN") as copy:
            for airport in AIRPORTS:
                copy.write_row(airport)

        with cursor.copy("COPY airlines (iata, name, country) FROM STDIN") as copy:
            for airline in AIRLINES:
                copy.write_row((airline.iata, airline.name, airline.country))

        fares: list[tuple] = []
        flights = 0
        with cursor.copy(
            "COPY flights (id, flight_number, airline_iata, origin_iata, destination_iata, "
            "departure_at, arrival_at, duration_minutes, distance_km, aircraft) FROM STDIN"
        ) as copy:
            for flight_row, fare_rows in generate_rows(services, start_date, days, random_seed):
                copy.write_row(flight_row)
                fares.extend(fare_rows)
                flights += 1

        with cursor.copy(
            "COPY flight_fares (flight_id, fare_class, price, currency, seats_total, seats_available) FROM STDIN"
        ) as copy:
            for fare_row in fares:
                copy.write_row(fare_row)

        cursor.execute("SELECT setval(pg_get_serial_sequence('flights', 'id'), (SELECT max(id) FROM flights))")
        cursor.execute("ANALYZE flights")
        cursor.execute("ANALYZE flight_fares")

    logger.info(
        "Seeded flights",
        extra={
            "fields": {
                "airports": len(AIRPORTS),
                "airlines": len(AIRLINES),
                "daily_services": len(services),
                "flights": flights,
                "fares": len(fares),
                "days": days,
                "seconds": round(time.perf_counter() - started, 1),
            }
        },
    )
