from functools import lru_cache

from pydantic import SecretStr
from tripnest_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "bookings-svc"

    # Internal (east-west) service URLs. These calls never go through the gateway.
    flights_service_url: str = "http://flights-svc:8000"
    hotels_service_url: str = "http://hotels-svc:8000"
    upstream_timeout_seconds: float = 5.0

    # Fernet key used to encrypt passport numbers at rest.
    passport_encryption_key: SecretStr


@lru_cache
def get_settings() -> Settings:
    return Settings()
