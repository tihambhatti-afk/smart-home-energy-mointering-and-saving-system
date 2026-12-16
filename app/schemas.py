from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

# Timestamps are stored as naive UTC; always send them to clients with a Z suffix.
UtcDT = Annotated[datetime, PlainSerializer(lambda d: d.isoformat() + "Z", return_type=str)]
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: str = Field(pattern=EMAIL, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str
    role: str


class UserOut(Orm):
    id: int
    email: str
    role: str
    created_at: UtcDT


class RoleIn(BaseModel):
    role: str = Field(pattern="^(user|admin)$")


class DeviceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class DeviceOut(BaseModel):
    id: int
    name: str
    created_at: UtcDT
    last_seen: UtcDT | None
    total_energy_wh: float
    online: bool


class DeviceCreated(DeviceOut):
    api_key: str


class ReadingIn(BaseModel):
    voltage: float = Field(ge=0, le=100, description="Volts")
    current: float = Field(ge=0, le=100, description="Amps")


class ReadingOut(Orm):
    ts: UtcDT
    voltage: float
    current: float
    power: float
    energy_wh: float


class AlertOut(Orm):
    id: int
    device_id: int
    ts: UtcDT
    kind: str
    value: float
    limit: float
    acknowledged: bool


class SettingsIO(BaseModel):
    cost_limit: float | None = Field(default=None, gt=0)
    tariff_per_kwh: float = Field(ge=0, le=100000)
    currency: str = Field(min_length=1, max_length=8)
    power_limit_w: float | None = Field(default=None, gt=0)
    energy_limit_wh: float | None = Field(default=None, gt=0)


class LatestOut(BaseModel):
    device: DeviceOut
    reading: ReadingOut | None
    energy_today_wh: float
    cost_today: float
    cost_total: float
    currency: str
    active_alerts: int


class IngestOut(BaseModel):
    power: float
    energy_wh: float
    alerts_raised: list[str]
