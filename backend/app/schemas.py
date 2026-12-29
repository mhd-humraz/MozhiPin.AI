from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StrictBool,
    field_validator,
    model_validator,
)

Mode = Literal["academic", "meeting"]
Days = Annotated[int, Field(strict=True, ge=1, le=365)]
Username = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.-]{3,40}$")]
Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    username: Username
    password: Password


class PasswordChange(Input):
    current: Password
    password: Password


class Retention(Input):
    retention_days: Days


class Intake(Input):
    title: str = Field(min_length=1, max_length=160)
    mode: Mode
    recorded_at: datetime
    time_zone: str = Field(max_length=64)
    language: Literal["auto", "en", "ml", "mixed"]
    consent: StrictBool
    notice_version: Literal["1", "2"]
    source: Literal["import", "tab"] = "import"
    source_host: str | None = Field(
        default=None, max_length=253, pattern=r"^[a-zA-Z0-9.:-]+$"
    )
    interrupted: StrictBool = False
    confirmed_at: datetime | None = None
    retention_days: Days | None = None

    @field_validator("title")
    @classmethod
    def valid_title(cls, v):
        if not v.strip() or any(ord(c) < 32 for c in v):
            raise ValueError("title")
        return v.strip()

    @field_validator("time_zone")
    @classmethod
    def valid_zone(cls, v):
        try:
            ZoneInfo(v)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("time_zone")
        return v

    @model_validator(mode="after")
    def local_time(self):
        # The form supplies a wall-clock time in the named IANA zone.
        if self.source == "tab":
            if (
                not self.source_host
                or self.notice_version != "2"
                or not self.confirmed_at
                or not self.confirmed_at.tzinfo
            ):
                raise ValueError("consent")
        elif self.source_host or self.interrupted or self.confirmed_at:
            raise ValueError("source")
        if not self.consent:
            raise ValueError("consent")
        if self.recorded_at.year < 1900 or self.recorded_at.year > 9998:
            raise ValueError("recorded_at")
        zone = ZoneInfo(self.time_zone)
        if self.recorded_at.tzinfo is None:
            local = self.recorded_at.replace(tzinfo=zone)
            if datetime.fromtimestamp(local.timestamp(), zone) != local:
                raise ValueError("recorded_at")
            self.recorded_at = local
        return self
