"""Settings. Each one can be overridden by an environment variable of the same name."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Ports 5433 and 6380 avoid clashing with other projects on the same machine.
    database_url: str = "postgresql://courier:courier@localhost:5433/courier"
    redis_url: str = "redis://localhost:6380/0"
    delivery_timeout_seconds: float = 5.0


settings = Settings()
