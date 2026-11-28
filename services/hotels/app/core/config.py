from functools import lru_cache

from tripnest_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "hotels-svc"

    max_stay_nights: int = 30
    seed_days: int = 120  # longer than flights so a stay can start on the last flight day
    seed_random: int = 7


@lru_cache
def get_settings() -> Settings:
    return Settings()
