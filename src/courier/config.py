"""Settings. Each one can be overridden by an environment variable of the same name."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Ports 5433 and 6380 avoid clashing with other projects on the same machine.
    database_url: str = "postgresql://courier:courier@localhost:5433/courier"
    redis_url: str = "redis://localhost:6380/0"
    delivery_timeout_seconds: float = 5.0

    # Retries wait about 10s, 20s, 40s and so on, but never more than an hour.
    max_attempts: int = 10
    retry_base_seconds: float = 10.0
    retry_max_seconds: float = 3600.0
    # If a worker goes silent for this long, assume it crashed and try the event again.
    lease_seconds: float = 60.0


settings = Settings()
