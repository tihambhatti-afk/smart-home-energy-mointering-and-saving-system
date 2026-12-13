"""Core energy logic: power, energy integration, cost and threshold alerts."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Alert, Device, Reading, UserSettings, utcnow


def get_settings(db: Session, user_id: int) -> UserSettings:
    s = db.get(UserSettings, user_id)
    if s is None:
        s = UserSettings(user_id=user_id)
        db.add(s)
        db.flush()
    return s


def is_online(device: Device, now: datetime | None = None) -> bool:
    if device.last_seen is None:
        return False
    return ((now or utcnow()) - device.last_seen).total_seconds() <= settings.ONLINE_SECONDS


def energy_today_wh(db: Session, device: Device, now: datetime | None = None) -> float:
    now = now or utcnow()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    baseline = db.scalar(
        select(Reading.energy_wh)
        .where(Reading.device_id == device.id, Reading.ts < start)
        .order_by(Reading.ts.desc())
        .limit(1)
    )
    return max(device.total_energy_wh - (baseline or 0.0), 0.0)


def cost(energy_wh: float, tariff_per_kwh: float) -> float:
    return round(energy_wh / 1000.0 * tariff_per_kwh, 4)


def _raise_alert(db: Session, device: Device, kind: str, value: float, limit: float) -> bool:
    open_alert = db.scalar(
        select(Alert.id).where(Alert.device_id == device.id, Alert.kind == kind, Alert.acknowledged.is_(False))
    )
    if open_alert:  # one open alert per kind until the user acknowledges it
        return False
    db.add(Alert(device_id=device.id, kind=kind, value=round(value, 3), limit=limit))
    return True


def ingest_reading(db: Session, device: Device, voltage: float, current: float) -> tuple[Reading, list[str]]:
    now = utcnow()
    power = voltage * current  # FR-02: P = V x I

    if device.last_seen is not None:  # FR-03: integrate P over time (Wh)
        dt = (now - device.last_seen).total_seconds()
        if 0 < dt <= settings.MAX_GAP_SECONDS:
            device.total_energy_wh += power * dt / 3600.0

    device.last_seen = now
    reading = Reading(
        device_id=device.id, ts=now, voltage=voltage, current=current,
        power=round(power, 4), energy_wh=round(device.total_energy_wh, 6),
    )
    db.add(reading)

    raised: list[str] = []
    cfg = get_settings(db, device.owner_id)
    if cfg.power_limit_w is not None and power > cfg.power_limit_w:
        if _raise_alert(db, device, "power", power, cfg.power_limit_w):
            raised.append("power")
    if cfg.energy_limit_wh is not None:
        today = energy_today_wh(db, device, now)
        if today > cfg.energy_limit_wh and _raise_alert(db, device, "energy", today, cfg.energy_limit_wh):
            raised.append("energy")

    db.commit()
    return reading, raised
