from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://app:app@db:5432/marketplace"
    service_name: str = "marketplace-products"
    service_version: str = "1.0.0"

    # JWT (§9)
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 1800       # 30 минут
    refresh_token_ttl_seconds: int = 1209600   # 14 дней

    # Rate-limit заказов (§7). N — конфигурируемый параметр.
    order_rate_limit_seconds: int = 5


settings = Settings()
