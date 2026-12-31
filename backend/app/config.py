from pathlib import Path
from typing import Literal
from urllib.parse import quote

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

    redis_password: SecretStr | None = None
    redis_url: SecretStr | None = None
    whisper_model: str = Field(default="small", pattern=r"^[A-Za-z0-9_-]+$")
    ollama_model: str = Field(
        default="qwen3:0.6b", pattern=r"^[A-Za-z0-9_.-]+(:[A-Za-z0-9_.-]+)?$"
    )
    ollama_port: int = Field(default=11434, ge=1024, le=65535)
    ollama_context: int = Field(default=4096, ge=4096, le=32768)
    ollama_timeout: int = Field(default=180, ge=5, le=600)
    ollama_retries: int = Field(default=1, ge=0, le=2)
    whisper_device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_hotwords: str = Field(default="", max_length=500)

    @property
    def model_dir(self):
        return ROOT / "private" / "models" / self.whisper_model

    @property
    def broker(self):
        if self.redis_url:
            return self.redis_url.get_secret_value()
        if self.redis_password:
            password = quote(self.redis_password.get_secret_value(), safe="")
            return f"redis://:{password}@127.0.0.1:56379/0"
        return None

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
