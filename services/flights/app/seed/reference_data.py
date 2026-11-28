"""Real-world reference data: major airports and airlines (public IATA data)."""

from typing import NamedTuple


class AirportRow(NamedTuple):
    iata: str
    name: str
    city: str
    country: str
    latitude: float
    longitude: float
    timezone: str


class AirlineRow(NamedTuple):
    iata: str
    name: str
    country: str
    hubs: tuple[str, ...]
    long_haul_fleet: tuple[str, ...]


AIRPORTS: list[AirportRow] = [
    # Middle East & Africa
    AirportRow("DXB", "Dubai International Airport", "Dubai", "AE", 25.2532, 55.3657, "Asia/Dubai"),
    AirportRow("AUH", "Zayed International Airport", "Abu Dhabi", "AE", 24.4330, 54.6511, "Asia/Dubai"),
    AirportRow("DOH", "Hamad International Airport", "Doha", "QA", 25.2731, 51.6081, "Asia/Qatar"),
    AirportRow("RUH", "King Khalid International Airport", "Riyadh", "SA", 24.9576, 46.6988, "Asia/Riyadh"),
    AirportRow("JED", "King Abdulaziz International Airport", "Jeddah", "SA", 21.6796, 39.1565, "Asia/Riyadh"),
    AirportRow("IST", "Istanbul Airport", "Istanbul", "TR", 41.2753, 28.7519, "Europe/Istanbul"),
    AirportRow("CAI", "Cairo International Airport", "Cairo", "EG", 30.1219, 31.4056, "Africa/Cairo"),
    AirportRow("JNB", "O. R. Tambo International Airport", "Johannesburg", "ZA", -26.1367, 28.2411, "Africa/Johannesburg"),
    AirportRow("CPT", "Cape Town International Airport", "Cape Town", "ZA", -33.9715, 18.6021, "Africa/Johannesburg"),
    AirportRow("NBO", "Jomo Kenyatta International Airport", "Nairobi", "KE", -1.3192, 36.9278, "Africa/Nairobi"),
    # Europe
    AirportRow("LHR", "Heathrow Airport", "London", "GB", 51.4700, -0.4543, "Europe/London"),
    AirportRow("LGW", "Gatwick Airport", "London", "GB", 51.1537, -0.1821, "Europe/London"),
    AirportRow("CDG", "Paris Charles de Gaulle Airport", "Paris", "FR", 49.0097, 2.5479, "Europe/Paris"),
    AirportRow("AMS", "Amsterdam Airport Schiphol", "Amsterdam", "NL", 52.3105, 4.7683, "Europe/Amsterdam"),
    AirportRow("FRA", "Frankfurt Airport", "Frankfurt", "DE", 50.0379, 8.5622, "Europe/Berlin"),
    AirportRow("MUC", "Munich Airport", "Munich", "DE", 48.3537, 11.7750, "Europe/Berlin"),
    AirportRow("MAD", "Adolfo Suárez Madrid–Barajas Airport", "Madrid", "ES", 40.4983, -3.5676, "Europe/Madrid"),
    AirportRow("BCN", "Josep Tarradellas Barcelona–El Prat Airport", "Barcelona", "ES", 41.2974, 2.0833, "Europe/Madrid"),
    AirportRow("FCO", "Leonardo da Vinci–Fiumicino Airport", "Rome", "IT", 41.8003, 12.2389, "Europe/Rome"),
    AirportRow("ZRH", "Zurich Airport", "Zurich", "CH", 47.4582, 8.5555, "Europe/Zurich"),
    AirportRow("VIE", "Vienna International Airport", "Vienna", "AT", 48.1103, 16.5697, "Europe/Vienna"),
    AirportRow("CPH", "Copenhagen Airport", "Copenhagen", "DK", 55.6180, 12.6508, "Europe/Copenhagen"),
    AirportRow("DUB", "Dublin Airport", "Dublin", "IE", 53.4264, -6.2499, "Europe/Dublin"),
    AirportRow("LIS", "Humberto Delgado Airport", "Lisbon", "PT", 38.7742, -9.1342, "Europe/Lisbon"),
    AirportRow("ATH", "Athens International Airport", "Athens", "GR", 37.9364, 23.9445, "Europe/Athens"),
    # Americas
    AirportRow("JFK", "John F. Kennedy International Airport", "New York", "US", 40.6413, -73.7781, "America/New_York"),
    AirportRow("EWR", "Newark Liberty International Airport", "New York", "US", 40.6895, -74.1745, "America/New_York"),
    AirportRow("LAX", "Los Angeles International Airport", "Los Angeles", "US", 33.9416, -118.4085, "America/Los_Angeles"),
    AirportRow("SFO", "San Francisco International Airport", "San Francisco", "US", 37.6213, -122.3790, "America/Los_Angeles"),
    AirportRow("ORD", "O'Hare International Airport", "Chicago", "US", 41.9742, -87.9073, "America/Chicago"),
    AirportRow("ATL", "Hartsfield–Jackson Atlanta International Airport", "Atlanta", "US", 33.6407, -84.4277, "America/New_York"),
    AirportRow("MIA", "Miami International Airport", "Miami", "US", 25.7959, -80.2870, "America/New_York"),
    AirportRow("SEA", "Seattle–Tacoma International Airport", "Seattle", "US", 47.4502, -122.3088, "America/Los_Angeles"),
    AirportRow("YYZ", "Toronto Pearson International Airport", "Toronto", "CA", 43.6777, -79.6248, "America/Toronto"),
    AirportRow("YVR", "Vancouver International Airport", "Vancouver", "CA", 49.1967, -123.1815, "America/Vancouver"),
    AirportRow("MEX", "Mexico City International Airport", "Mexico City", "MX", 19.4361, -99.0719, "America/Mexico_City"),
    AirportRow("GRU", "São Paulo/Guarulhos International Airport", "São Paulo", "BR", -23.4356, -46.4731, "America/Sao_Paulo"),
    AirportRow("EZE", "Ministro Pistarini International Airport", "Buenos Aires", "AR", -34.8222, -58.5358, "America/Argentina/Buenos_Aires"),
    AirportRow("BOG", "El Dorado International Airport", "Bogotá", "CO", 4.7016, -74.1469, "America/Bogota"),
    # Asia-Pacific
    AirportRow("SIN", "Singapore Changi Airport", "Singapore", "SG", 1.3644, 103.9915, "Asia/Singapore"),
    AirportRow("HKG", "Hong Kong International Airport", "Hong Kong", "HK", 22.3080, 113.9185, "Asia/Hong_Kong"),
    AirportRow("NRT", "Narita International Airport", "Tokyo", "JP", 35.7720, 140.3929, "Asia/Tokyo"),
    AirportRow("HND", "Haneda Airport", "Tokyo", "JP", 35.5494, 139.7798, "Asia/Tokyo"),
    AirportRow("ICN", "Incheon International Airport", "Seoul", "KR", 37.4602, 126.4407, "Asia/Seoul"),
    AirportRow("PEK", "Beijing Capital International Airport", "Beijing", "CN", 40.0799, 116.6031, "Asia/Shanghai"),
    AirportRow("PVG", "Shanghai Pudong International Airport", "Shanghai", "CN", 31.1443, 121.8083, "Asia/Shanghai"),
    AirportRow("BKK", "Suvarnabhumi Airport", "Bangkok", "TH", 13.6900, 100.7501, "Asia/Bangkok"),
    AirportRow("KUL", "Kuala Lumpur International Airport", "Kuala Lumpur", "MY", 2.7456, 101.7099, "Asia/Kuala_Lumpur"),
    AirportRow("DEL", "Indira Gandhi International Airport", "Delhi", "IN", 28.5562, 77.1000, "Asia/Kolkata"),
    AirportRow("BOM", "Chhatrapati Shivaji Maharaj International Airport", "Mumbai", "IN", 19.0896, 72.8656, "Asia/Kolkata"),
    AirportRow("DAC", "Hazrat Shahjalal International Airport", "Dhaka", "BD", 23.8433, 90.3978, "Asia/Dhaka"),
    AirportRow("SYD", "Sydney Kingsford Smith Airport", "Sydney", "AU", -33.9399, 151.1753, "Australia/Sydney"),
    AirportRow("MEL", "Melbourne Airport", "Melbourne", "AU", -37.6690, 144.8410, "Australia/Melbourne"),
    AirportRow("AKL", "Auckland Airport", "Auckland", "NZ", -37.0082, 174.7850, "Pacific/Auckland"),
]

_WIDEBODY = ("Boeing 787-9", "Airbus A350-900", "Boeing 777-300ER")

AIRLINES: list[AirlineRow] = [
    AirlineRow("EK", "Emirates", "AE", ("DXB",), ("Airbus A380-800", "Boeing 777-300ER")),
    AirlineRow("QR", "Qatar Airways", "QA", ("DOH",), ("Airbus A350-900", "Boeing 777-300ER", "Boeing 787-9")),
    AirlineRow("EY", "Etihad Airways", "AE", ("AUH",), ("Boeing 787-9", "Airbus A350-900")),
    AirlineRow("TK", "Turkish Airlines", "TR", ("IST",), _WIDEBODY),
    AirlineRow("SV", "Saudia", "SA", ("RUH", "JED"), ("Boeing 787-9", "Boeing 777-300ER")),
    AirlineRow("BA", "British Airways", "GB", ("LHR",), ("Boeing 777-300ER", "Airbus A350-900", "Boeing 787-9")),
    AirlineRow("AF", "Air France", "FR", ("CDG",), ("Boeing 777-300ER", "Airbus A350-900")),
    AirlineRow("KL", "KLM", "NL", ("AMS",), ("Boeing 787-9", "Boeing 777-300ER")),
    AirlineRow("LH", "Lufthansa", "DE", ("FRA", "MUC"), ("Airbus A350-900", "Boeing 787-9")),
    AirlineRow("LX", "SWISS", "CH", ("ZRH",), ("Boeing 777-300ER",)),
    AirlineRow("IB", "Iberia", "ES", ("MAD",), ("Airbus A350-900",)),
    AirlineRow("AA", "American Airlines", "US", ("JFK", "MIA", "ORD"), ("Boeing 787-9", "Boeing 777-300ER")),
    AirlineRow("DL", "Delta Air Lines", "US", ("ATL", "SEA", "LAX"), ("Airbus A350-900",)),
    AirlineRow("UA", "United Airlines", "US", ("SFO", "EWR", "ORD"), ("Boeing 787-9", "Boeing 777-300ER")),
    AirlineRow("AC", "Air Canada", "CA", ("YYZ", "YVR"), ("Boeing 787-9",)),
    AirlineRow("SQ", "Singapore Airlines", "SG", ("SIN",), ("Airbus A350-900", "Airbus A380-800", "Boeing 777-300ER")),
    AirlineRow("CX", "Cathay Pacific", "HK", ("HKG",), ("Airbus A350-900", "Boeing 777-300ER")),
    AirlineRow("NH", "All Nippon Airways", "JP", ("HND", "NRT"), ("Boeing 787-9", "Boeing 777-300ER")),
    AirlineRow("QF", "Qantas", "AU", ("SYD", "MEL"), ("Airbus A380-800", "Boeing 787-9")),
    AirlineRow("BG", "Biman Bangladesh Airlines", "BD", ("DAC",), ("Boeing 787-9", "Boeing 777-300ER")),
]

# Routes that must exist so demo scripts can rely on them.
KEY_ROUTES: list[tuple[str, str, str]] = [
    ("EK", "DXB", "LHR"),
    ("EK", "DXB", "JFK"),
    ("EK", "DXB", "NRT"),
    ("EK", "DXB", "DAC"),
    ("BA", "LHR", "JFK"),
    ("BA", "LHR", "DXB"),
    ("QR", "DOH", "DAC"),
    ("SQ", "SIN", "SYD"),
    ("BG", "DAC", "DXB"),
    ("BG", "DAC", "LHR"),
    ("UA", "SFO", "NRT"),
    ("AF", "CDG", "JFK"),
]

# (economy, premium economy, business) seats per aircraft type.
CABIN_CONFIG: dict[str, tuple[int, int, int]] = {
    "Airbus A380-800": (399, 56, 76),
    "Boeing 777-300ER": (304, 24, 42),
    "Airbus A350-900": (253, 24, 42),
    "Boeing 787-9": (234, 28, 28),
    "Airbus A330-300": (236, 0, 30),
    "Airbus A321neo": (182, 0, 16),
    "Boeing 737 MAX 8": (162, 0, 16),
    "Airbus A320neo": (150, 0, 12),
}
MEDIUM_HAUL_FLEET = ("Airbus A321neo", "Boeing 737 MAX 8", "Airbus A330-300")
SHORT_HAUL_FLEET = ("Airbus A320neo", "Boeing 737 MAX 8")
