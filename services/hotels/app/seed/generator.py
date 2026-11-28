"""Generates hotels and nightly room inventory for every city TripNest flies to.

Cities, countries and neighbourhoods are real; hotel properties are fictional
(no real hotel brands). Pricing reflects city cost level, star rating,
weekends and seasonality.
"""

import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple


class City(NamedTuple):
    name: str
    country: str
    airport: str
    cost_index: float
    neighbourhoods: tuple[str, ...]


CITIES: list[City] = [
    City("Dubai", "AE", "DXB", 1.3, ("Downtown", "Dubai Marina", "Deira", "Jumeirah", "Business Bay")),
    City("Abu Dhabi", "AE", "AUH", 1.2, ("Corniche", "Saadiyat Island", "Al Maryah Island")),
    City("Doha", "QA", "DOH", 1.2, ("West Bay", "The Pearl", "Msheireb")),
    City("Riyadh", "SA", "RUH", 1.1, ("Olaya", "Al Malqa", "Diplomatic Quarter")),
    City("Jeddah", "SA", "JED", 1.0, ("Al Balad", "Corniche", "Al Hamra")),
    City("Istanbul", "TR", "IST", 0.9, ("Sultanahmet", "Beyoğlu", "Beşiktaş", "Kadıköy")),
    City("Cairo", "EG", "CAI", 0.6, ("Zamalek", "Garden City", "Downtown", "Giza")),
    City("Johannesburg", "ZA", "JNB", 0.8, ("Sandton", "Rosebank", "Melrose Arch")),
    City("Cape Town", "ZA", "CPT", 0.9, ("V&A Waterfront", "City Bowl", "Camps Bay", "Sea Point")),
    City("Nairobi", "KE", "NBO", 0.8, ("Westlands", "Karen", "Kilimani")),
    City("London", "GB", "LHR", 1.6, ("Covent Garden", "Shoreditch", "Kensington", "Southbank", "Mayfair")),
    City("Paris", "FR", "CDG", 1.5, ("Le Marais", "Saint-Germain", "Montmartre", "Opéra")),
    City("Amsterdam", "NL", "AMS", 1.4, ("Jordaan", "De Pijp", "Canal Belt", "Oud-West")),
    City("Frankfurt", "DE", "FRA", 1.2, ("Sachsenhausen", "Westend", "Altstadt")),
    City("Munich", "DE", "MUC", 1.3, ("Altstadt", "Schwabing", "Maxvorstadt")),
    City("Madrid", "ES", "MAD", 1.1, ("Sol", "Salamanca", "Malasaña", "Chamberí")),
    City("Barcelona", "ES", "BCN", 1.2, ("Gothic Quarter", "Eixample", "El Born", "Gràcia")),
    City("Rome", "IT", "FCO", 1.3, ("Trastevere", "Monti", "Centro Storico", "Prati")),
    City("Zurich", "CH", "ZRH", 1.8, ("Altstadt", "Seefeld", "Zurich West")),
    City("Vienna", "AT", "VIE", 1.2, ("Innere Stadt", "Neubau", "Leopoldstadt")),
    City("Copenhagen", "DK", "CPH", 1.5, ("Nyhavn", "Vesterbro", "Nørrebro")),
    City("Dublin", "IE", "DUB", 1.4, ("Temple Bar", "Ballsbridge", "Docklands")),
    City("Lisbon", "PT", "LIS", 1.0, ("Alfama", "Chiado", "Baixa", "Príncipe Real")),
    City("Athens", "GR", "ATH", 0.9, ("Plaka", "Kolonaki", "Monastiraki")),
    City("New York", "US", "JFK", 1.7, ("Midtown", "SoHo", "Lower East Side", "Upper West Side", "Brooklyn Heights")),
    City("Los Angeles", "US", "LAX", 1.4, ("Santa Monica", "Downtown", "Hollywood", "Venice")),
    City("San Francisco", "US", "SFO", 1.6, ("Union Square", "SoMa", "Nob Hill", "Fisherman's Wharf")),
    City("Chicago", "US", "ORD", 1.3, ("The Loop", "River North", "Gold Coast")),
    City("Atlanta", "US", "ATL", 1.1, ("Midtown", "Buckhead", "Downtown")),
    City("Miami", "US", "MIA", 1.4, ("South Beach", "Brickell", "Wynwood")),
    City("Seattle", "US", "SEA", 1.3, ("Belltown", "Capitol Hill", "Pioneer Square")),
    City("Toronto", "CA", "YYZ", 1.2, ("Entertainment District", "Yorkville", "Distillery District")),
    City("Vancouver", "CA", "YVR", 1.3, ("Gastown", "Coal Harbour", "Yaletown")),
    City("Mexico City", "MX", "MEX", 0.7, ("Roma Norte", "Condesa", "Polanco", "Centro Histórico")),
    City("São Paulo", "BR", "GRU", 0.8, ("Jardins", "Vila Madalena", "Itaim Bibi")),
    City("Buenos Aires", "AR", "EZE", 0.7, ("Palermo", "Recoleta", "San Telmo")),
    City("Bogotá", "CO", "BOG", 0.6, ("Chapinero", "La Candelaria", "Usaquén")),
    City("Singapore", "SG", "SIN", 1.5, ("Marina Bay", "Orchard", "Chinatown", "Clarke Quay")),
    City("Hong Kong", "HK", "HKG", 1.4, ("Central", "Tsim Sha Tsui", "Causeway Bay", "Wan Chai")),
    City("Tokyo", "JP", "HND", 1.3, ("Shinjuku", "Shibuya", "Ginza", "Asakusa", "Roppongi")),
    City("Seoul", "KR", "ICN", 1.1, ("Myeongdong", "Gangnam", "Hongdae", "Itaewon")),
    City("Beijing", "CN", "PEK", 0.9, ("Dongcheng", "Chaoyang", "Wangfujing")),
    City("Shanghai", "CN", "PVG", 1.0, ("The Bund", "Jing'an", "French Concession", "Lujiazui")),
    City("Bangkok", "TH", "BKK", 0.6, ("Sukhumvit", "Silom", "Riverside", "Siam")),
    City("Kuala Lumpur", "MY", "KUL", 0.6, ("Bukit Bintang", "KLCC", "Chinatown")),
    City("Delhi", "IN", "DEL", 0.5, ("Connaught Place", "Aerocity", "Hauz Khas")),
    City("Mumbai", "IN", "BOM", 0.6, ("Colaba", "Bandra", "Lower Parel", "Juhu")),
    City("Dhaka", "BD", "DAC", 0.5, ("Gulshan", "Banani", "Dhanmondi", "Motijheel")),
    City("Sydney", "AU", "SYD", 1.4, ("Circular Quay", "Darling Harbour", "Surry Hills", "Bondi")),
    City("Melbourne", "AU", "MEL", 1.3, ("CBD", "Southbank", "Fitzroy", "St Kilda")),
    City("Auckland", "NZ", "AKL", 1.2, ("Viaduct Harbour", "Ponsonby", "Parnell")),
]

NAME_PATTERNS = (
    "The {n} House",
    "Harbor View {c}",
    "{c} Grand",
    "Skyline Residences {c}",
    "The Lantern {n}",
    "Garden Court {c}",
    "{n} Boutique Hotel",
    "The Meridian Loft {c}",
    "Old Town Inn {n}",
    "Northstar Suites {c}",
)
AMENITIES = (
    "Free Wi-Fi", "Pool", "Spa", "Gym", "Airport shuttle", "Restaurant", "Bar",
    "Breakfast included", "Rooftop terrace", "Business center", "Pet friendly", "Parking",
)
ROOM_TYPES: dict[int, list[tuple[str, str, int, float]]] = {
    # stars -> (name, bed, capacity, price multiplier)
    3: [("Standard Queen", "1 queen bed", 2, 1.0), ("Twin Room", "2 single beds", 2, 1.05), ("Family Room", "2 double beds", 4, 1.6)],
    4: [("Superior King", "1 king bed", 2, 1.0), ("Deluxe Twin", "2 single beds", 2, 1.1), ("Family Suite", "2 queen beds", 4, 1.8)],
    5: [("Deluxe King", "1 king bed", 2, 1.0), ("Premier Room", "1 king bed", 2, 1.35), ("Executive Suite", "1 king bed + sofa bed", 3, 2.4)],
}
BASE_PRICE_BY_STARS = {3: 85, 4: 150, 5: 290}


@dataclass(frozen=True)
class GeneratedHotel:
    id: int
    row: tuple
    room_types: list[tuple]  # (id, hotel_id, name, bed, capacity, base_price, rooms_total)


def generate_hotels(seed: int) -> list[GeneratedHotel]:
    rng = random.Random(seed)
    hotels: list[GeneratedHotel] = []
    room_type_id = 0
    for city in CITIES:
        patterns = rng.sample(NAME_PATTERNS, 6)
        for pattern in patterns:
            hotel_id = len(hotels) + 1
            neighbourhood = rng.choice(city.neighbourhoods)
            stars = rng.choices((3, 4, 5), weights=(3, 4, 3))[0]
            rating = Decimal(str(round(rng.uniform(6.8 + stars * 0.3, 9.8), 1)))
            name = pattern.format(c=city.name, n=neighbourhood)
            amenities = sorted(rng.sample(AMENITIES, rng.randint(4, 8) if stars < 5 else rng.randint(7, 10)))
            row = (
                hotel_id,
                name,
                city.name,
                city.country,
                city.airport,
                stars,
                rating,
                f"{rng.randint(1, 240)} {neighbourhood} Street, {city.name}",
                f"A {stars}-star stay in {neighbourhood}, {city.name}, rated {rating}/10 by TripNest travelers.",
                amenities,
            )
            base = BASE_PRICE_BY_STARS[stars] * city.cost_index * rng.uniform(0.85, 1.2)
            room_types = []
            for rt_name, bed, capacity, multiplier in ROOM_TYPES[stars]:
                room_type_id += 1
                room_types.append(
                    (room_type_id, hotel_id, rt_name, bed, capacity, Decimal(str(round(base * multiplier))), rng.randint(4, 20))
                )
            hotels.append(GeneratedHotel(hotel_id, row, room_types))
    return hotels


def generate_inventory(hotels: list[GeneratedHotel], start: date, days: int, seed: int) -> Iterator[tuple]:
    """Yields (room_type_id, night, rooms_total, rooms_available, price)."""
    rng = random.Random(seed + 1)
    for hotel in hotels:
        for room_type_id, _, _, _, _, base_price, rooms_total in hotel.room_types:
            for offset in range(days):
                night = start + timedelta(days=offset)
                weekend = 1.2 if night.weekday() in (4, 5) else 1.0
                season = 1.25 if night.month == 12 and night.day >= 18 else 1.0
                price = Decimal(str(round(float(base_price) * weekend * season * rng.uniform(0.92, 1.1))))
                rooms_available = max(0, rooms_total - rng.randint(0, rooms_total // 2))
                yield (room_type_id, night, rooms_total, rooms_available, price)
