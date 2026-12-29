from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    postgres_password: SecretStr | None = None
    database_url: SecretStr | None = None
    extension_id: str = Field(pattern=r"^[a-p]{32}$")
    storage_dir: Path = Path("private/media")
    login_minutes: int = Field(default=60, ge=1, le=1440)

    @property
    def media(self):
        return ROOT / self.storage_dir

    @property
    def url(self):
        if self.database_url:
            return self.database_url.get_secret_value()
        if not self.postgres_password or not self.postgres_password.get_secret_value():
            raise RuntimeError("Configure the database in .env")
        return URL.create(
            "postgresql+psycopg",
            username="mozhipin",
            password=self.postgres_password.get_secret_value(),
            host="127.0.0.1",
            port=55432,
            database="mozhipin",
        )


settings = Settings()
