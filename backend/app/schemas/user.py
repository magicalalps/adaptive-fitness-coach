import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, field_validator


class UserProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    email: str
    display_name: str | None
    timezone: str
    units_preference: str
    birth_year: int | None
    sex_at_birth: str | None


class UserProfileUpdate(BaseModel):
    display_name: str | None = None
    timezone: str | None = None
    units_preference: str | None = None
    birth_year: int | None = None
    sex_at_birth: str | None = None

    @field_validator("timezone")
    @classmethod
    def must_be_iana_timezone(cls, value: str | None) -> str | None:
        # Day boundaries for analytics depend on this — reject anything
        # that isn't a real IANA zone (e.g. "Asia/Kolkata").
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone must be an IANA timezone name, e.g. 'Asia/Kolkata'") from exc
        return value
