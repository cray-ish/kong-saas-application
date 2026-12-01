from pydantic_settings import BaseSettings, SettingsConfigDict


class ServiceSettings(BaseSettings):
    """Settings shared by every service. Values come from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "tripnest-service"
    service_version: str = "1.0.0"
    environment: str = "local"
    log_level: str = "INFO"

    # Where traces and logs go (OTLP/HTTP base URL, e.g. http://otel-collector:4318). Empty: telemetry off.
    otel_exporter_otlp_endpoint: str = ""

    database_url: str
    db_pool_size: int = 5
