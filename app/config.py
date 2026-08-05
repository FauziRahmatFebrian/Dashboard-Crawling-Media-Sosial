from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    db_connection: str = "mysql"
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_database: str = "extract_content"
    db_username: str = "root"
    db_password: str = ""
    admin_api_key: str = "change-this-admin-key"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    cookies_dir: str = "./cookies"
    playwright_headless: bool = True
    request_timeout: int = 25
    session_secret: str = "change-this-session-secret"
    superadmin_email: str = "superadmin@goodeva.co.id"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def database_url(self) -> str:
        """Async driver URL — used by the app's own async engine."""
        if self.db_connection == "mysql":
            driver = "mysql+aiomysql"
        elif self.db_connection == "postgresql":
            driver = "postgresql+asyncpg"
        else:
            driver = self.db_connection
        user = quote_plus(self.db_username)
        if self.db_password:
            auth = f"{user}:{quote_plus(self.db_password)}"
        else:
            auth = user
        return f"{driver}://{auth}@{self.db_host}:{self.db_port}/{self.db_database}"


settings = Settings()
