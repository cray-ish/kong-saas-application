from functools import lru_cache

from tripnest_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "flights-svc"

    # Simulated latency of the external fare provider (GDS) consulted on every
    # search. Real travel platforms price fares through slow third-party systems;
    # this is what makes gateway caching worthwhile.
    gds_latency_ms: int = 200

    seed_days: int = 90
    seed_random: int = 42


@lru_cache
def get_settings() -> Settings:
    return Settings()
