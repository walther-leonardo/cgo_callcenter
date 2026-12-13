"""Validated, non-secret unit settings. Business targets/policies have separate contracts."""
from datetime import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .auth import AccessError


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Polling(StrictModel):
    operational: int = Field(default=60, ge=15, le=3600)
    cloudtalk: int = Field(default=60, ge=15, le=3600)
    tv: int = Field(default=60, ge=15, le=3600)
    effectiveness: int = Field(default=300, ge=30, le=3600)


class Retention(StrictModel):
    operational_days: int = Field(default=7, ge=1, le=365)


class Window(StrictModel):
    start: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    intensive: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    end: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")

    @model_validator(mode="after")
    def ordered(self):
        if not time.fromisoformat(self.start) < time.fromisoformat(self.intensive) < time.fromisoformat(self.end):
            raise ValueError("Los horarios deben estar en orden")
        return self


class AppointmentSchedule(StrictModel):
    timezone: Literal["America/Lima"] = "America/Lima"
    weekdays: Window = Field(default_factory=lambda: Window(start="08:00", intensive="17:00", end="19:00"))
    saturday: Window = Field(default_factory=lambda: Window(start="08:00", intensive="12:00", end="13:00"))
    sunday_enabled: Literal[False] = False
    normal_minutes: int = Field(default=5, ge=1, le=120)
    intensive_minutes: int = Field(default=3, ge=1, le=120)


CATALOG = {"polling": Polling, "retention": Retention, "appointment_schedule": AppointmentSchedule}


def validate_setting(name: str, value: dict) -> dict:
    if name not in CATALOG:
        raise AccessError(422, "Configuración desconocida")
    try:
        return CATALOG[name].model_validate(value).model_dump()
    except ValidationError:
        raise AccessError(422, "Configuración inválida") from None
