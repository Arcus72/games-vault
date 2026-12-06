from anyio.functools import lru_cache
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DEBUG: bool = False
    FRONTEND_URL: str = "http://localhost:80"
    DB_LINK: str
    STEAM_API_KEY: str
    OPENAI_API_KEY: str
    MODEL_NAME: str
    HF_TOKEN: str
    SMTP_USER: str
    SMTP_PASSWORD: str
    class Config:
        env_file = ".env"

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
