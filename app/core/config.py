from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # Lit les variables depuis .env
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "News Blog API"
    ENVIRONMENT: str = "dev"

    GOOGLE_NEWS_RSS_URL: str

    DB_HOST: str
    DB_PORT: int = 3306
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: str

    PUBLIC_SITE_URL: str = "http://localhost:3000"

    AUTO_SYNC_ENABLED: bool = False
    AUTO_SYNC_MINUTES: int = 10

settings = Settings()
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="News Blog API", alias="APP_NAME")
    environment: str = Field(default="dev", alias="ENVIRONMENT")

    google_news_rss_url: str = Field(
        default="https://news.google.com/rss?hl=fr&gl=FR&ceid=FR:fr",
        alias="GOOGLE_NEWS_RSS_URL",
    )

    # MySQL via tunnel SSH
    db_host: str = Field(default="127.0.0.1", alias="DB_HOST")
    db_port: int = Field(default=13306, alias="DB_PORT")
    db_name: str = Field(alias="DB_NAME")
    db_user: str = Field(alias="DB_USER")
    db_password: str = Field(alias="DB_PASSWORD")

    # utilisé pour construire l’URL locale /news/{slug}
    public_site_url: str = Field(default="http://localhost:3000", alias="PUBLIC_SITE_URL")

    # autosync (désactivé par défaut)
    auto_sync_enabled: bool = Field(default=False, alias="AUTO_SYNC_ENABLED")
    auto_sync_minutes: int = Field(default=10, alias="AUTO_SYNC_MINUTES")

    @property
    def database_url(self) -> str:
        # IMPORTANT: le password peut contenir des caractères spéciaux => url-encode
        from urllib.parse import quote_plus
        pwd = quote_plus(self.db_password)
        return f"mysql+pymysql://{self.db_user}:{pwd}@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"


settings = Settings()
