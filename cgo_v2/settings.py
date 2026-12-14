"""Validated, non-secret unit settings. Business targets/policies have separate contracts."""
from datetime import time,date
import json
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


class BackupRetention(StrictModel):
    retention_days: int = Field(default=7, ge=1, le=365)


class Recovery(StrictModel):
    retries: int = Field(default=3, ge=0, le=10)
    delay_seconds: int = Field(default=5, ge=0, le=3600)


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


class HistoricalSchedule(StrictModel):
    enabled: bool = False
    start_date: str = '2026-01-01'
    current_times: list[str] = Field(default_factory=lambda:['12:00','19:00'],min_length=2,max_length=8)
    previous_time: str = '03:00'

    @model_validator(mode='after')
    def bounded(self):
        first=date.fromisoformat(self.start_date)
        if first.day!=1 or first<date(2026,1,1):raise ValueError('Inicio histórico inválido')
        values=self.current_times+[self.previous_time]
        if len(set(self.current_times))!=len(self.current_times) or any(len(value)!=5 or time.fromisoformat(value).isoformat(timespec='minutes')!=value for value in values):
            raise ValueError('Horarios históricos inválidos')
        return self


CATALOG = {"polling": Polling, "retention": Retention, "appointment_schedule": AppointmentSchedule,'cloudtalk_schedule':AppointmentSchedule,"recovery":Recovery,'historical_schedule':HistoricalSchedule}


def historical_schedule(databases,unit):
    with databases.connect('config') as connection:
        row=connection.execute("SELECT value_json FROM settings WHERE unit=? AND name='historical_schedule'",(unit,)).fetchone()
    return HistoricalSchedule.model_validate(json.loads(row[0]) if row else {})


def validate_setting(name: str, value: dict) -> dict:
    if name not in CATALOG:
        raise AccessError(422, "Configuración desconocida")
    try:
        return CATALOG[name].model_validate(value).model_dump()
    except ValidationError:
        raise AccessError(422, "Configuración inválida") from None


def source_schedule(databases,unit,name='appointment_schedule'):
    if name not in {'appointment_schedule','cloudtalk_schedule'}:raise ValueError('Unknown source schedule')
    with databases.connect("config") as connection:
        row = connection.execute("SELECT value_json FROM settings WHERE unit=? AND name=?",(unit,name)).fetchone()
    return AppointmentSchedule.model_validate(json.loads(row[0]) if row else {}).model_dump()


def nonworking_holidays(databases,unit,on_date):
    day = on_date.isoformat()
    with databases.connect("config") as config:
        row = config.execute("SELECT 1 FROM target_reductions r WHERE unit=? AND agent_id IS NULL AND kind='holiday' AND from_date<=? AND to_date>=? AND NOT EXISTS(SELECT 1 FROM target_reductions newer WHERE newer.supersedes_id=r.id) LIMIT 1",(unit,day,day)).fetchone()
    return {day} if row else frozenset()
