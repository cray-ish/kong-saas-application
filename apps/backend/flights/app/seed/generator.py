"""Generates a realistic, deterministic 90-day flight schedule.

Airports and airlines are real. Schedules follow a hub-and-spoke pattern: each
airline flies from its hubs to a set of destinations, 1-3 times a day, in both
directions. Durations come from great-circle distances; prices depend on
distance, cabin, weekday and how close the departure date is.
"""

import math
import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.seed.reference_data import (
    AIRLINES,
    AIRPORTS,
    CABIN_CONFIG,
    KEY_ROUTES,
    MEDIUM_HAUL_FLEET,
    SHORT_HAUL_FLEET,
    AirlineRow,
    AirportRow,
)

DESTINATIONS_PER_HUB = 22
MIN_DISTANCE_KM = 300
FARE_CLASSES = ("ECONOMY", "PREMIUM_ECONOMY", "BUSINESS")


@dataclass(frozen=True)
class ScheduledService:
    """A flight number that operates every day at the same local time."""

    flight_number: str
    airline: str
    origin: AirportRow
    destination: AirportRow
    departure_local: time
    duration_minutes: int
    distance_km: int
    aircraft: str
    base_economy_price: float


def haversine_km(a: AirportRow, b: AirportRow) -> int:
    lat1, lon1, lat2, lon2 = map(math.radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return round(2 * 6371 * math.asin(math.sqrt(h)))


def _aircraft(airline: AirlineRow, distance: int, rng: random.Random) -> str:
    if distance > 5000:
        return rng.choice(airline.long_haul_fleet)
    if distance > 1500:
        return rng.choice(MEDIUM_HAUL_FLEET)
    return rng.choice(SHORT_HAUL_FLEET)


def build_schedule(seed: int) -> list[ScheduledService]:
    rng = random.Random(seed)
    airports = {a.iata: a for a in AIRPORTS}
    airlines = {a.iata: a for a in AIRLINES}

    # 1. Pick routes: key demo routes + random spokes from every hub.
    routes: set[tuple[str, str, str]] = set()
    for airline_code, origin, dest in KEY_ROUTES:
        routes.add((airline_code, origin, dest))
    for airline in AIRLINES:
        for hub in airline.hubs:
            candidates = [
                code
                for code in airports
                if code not in airline.hubs and haversine_km(airports[hub], airports[code]) >= MIN_DISTANCE_KM
            ]
            for dest in rng.sample(candidates, min(DESTINATIONS_PER_HUB, len(candidates))):
                routes.add((airline.iata, hub, dest))

    # 2. Every route flies in both directions, 1-3 times a day.
    services: list[ScheduledService] = []
    next_number = {code: 1 for code in airlines}
    for airline_code, hub, dest in sorted(routes):
        airline = airlines[airline_code]
        distance = haversine_km(airports[hub], airports[dest])
        aircraft = _aircraft(airline, distance, rng)
        duration = int(round((distance / 13.5 + 35) / 5) * 5)  # ~810 km/h cruise + taxi/climb
        base_price = (45 + distance * 0.075) * rng.uniform(0.85, 1.2)
        frequency = 1 if distance > 9000 else rng.choice((1, 2, 2, 3))
        for direction in ((hub, dest), (dest, hub)):
            for _ in range(frequency):
                services.append(
                    ScheduledService(
                        flight_number=f"{airline_code}{next_number[airline_code]:03d}",
                        airline=airline_code,
                        origin=airports[direction[0]],
                        destination=airports[direction[1]],
                        departure_local=time(rng.randint(6, 23), rng.choice((0, 15, 30, 45))),
                        duration_minutes=duration,
                        distance_km=distance,
                        aircraft=aircraft,
                        base_economy_price=base_price,
                    )
                )
                next_number[airline_code] += 1
    return services


def _price_factor(day: date, days_out: int, rng: random.Random) -> float:
    weekend = 1.15 if day.weekday() in (4, 6) else 1.0  # Fri/Sun peaks
    last_minute = 1 + max(0, 14 - days_out) / 14 * 0.6
    return weekend * last_minute * rng.uniform(0.9, 1.12)


def generate_rows(services: list[ScheduledService], start: date, days: int, seed: int) -> Iterator[tuple[tuple, list[tuple]]]:
    """Yields (flight_row, fare_rows) with explicit sequential flight IDs."""
    rng = random.Random(seed + 1)
    flight_id = 0
    for offset in range(days):
        day = start + timedelta(days=offset)
        for svc in services:
            flight_id += 1
            departure = datetime.combine(day, svc.departure_local, tzinfo=ZoneInfo(svc.origin.timezone)).astimezone(UTC)
            arrival = departure + timedelta(minutes=svc.duration_minutes)
            flight_row = (
                flight_id,
                svc.flight_number,
                svc.airline,
                svc.origin.iata,
                svc.destination.iata,
                departure,
                arrival,
                svc.duration_minutes,
                svc.distance_km,
                svc.aircraft,
            )

            economy = svc.base_economy_price * _price_factor(day, offset, rng)
            multipliers = (1.0, 1.75, 3.8)
            fare_rows: list[tuple] = []
            for fare_class, seats_total, multiplier in zip(FARE_CLASSES, CABIN_CONFIG[svc.aircraft], multipliers, strict=True):
                if seats_total == 0:
                    continue
                load_factor = rng.uniform(0.35, 0.95)  # seats already sold before TripNest
                seats_available = max(0, round(seats_total * (1 - load_factor)))
                price = Decimal(str(round(economy * multiplier))) + Decimal("0.00")
                fare_rows.append((flight_id, fare_class, price, "USD", seats_total, seats_available))
            yield flight_row, fare_rows
