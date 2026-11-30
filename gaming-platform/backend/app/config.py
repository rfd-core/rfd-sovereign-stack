from decimal import Decimal
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    environment: str = "development"
    database_url: str
    redis_url: str = "redis://redis:6379/0"
    jwt_secret: str
    rgs_api_secret: str
    max_single_win_sc: Decimal = Decimal("1000.00")
    min_redeem_sc: Decimal = Decimal("50.00")
    daily_amoe_sc: Decimal = Decimal("0.25")

    class Config:
        env_file = ".env"


settings = Settings()
