"""Core energy logic: power, energy integration, cost and threshold alerts."""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .models import Alert, CostBudget, Device, Reading, UserSettings, utcnow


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


def breaches(cfg, budget, power, energy):
    for kind, value, limit in (
        ("power", power, cfg.power_limit_w),
        ("energy", energy, cfg.energy_limit_wh),
        ("cost", cost(energy, cfg.tariff_per_kwh), budget.daily_limit if budget else None),
    ):
        if limit is not None and value > limit:
            yield kind, value, limit


def rebuild_alerts(db, device, cfg, budget, reset):
    """Reconcile daily maxima with the current rules, retaining unchanged dismissals."""
    day = func.date(Reading.ts)
    daily = db.execute(
        select(func.max(Reading.ts), func.max(Reading.power), func.max(Reading.energy_wh))
        .where(Reading.device_id == device.id).group_by(day).order_by(day)
    )
    existing = {}
    for alert in db.scalars(select(Alert).where(Alert.device_id == device.id).order_by(Alert.ts)):
        key = (alert.ts.date(), alert.kind)
        if key in existing:
            db.delete(alert)
        else:
            existing[key] = alert
    previous = 0
    for ts, peak, total in daily:
        for kind, value, limit in breaches(cfg, budget, peak, total - previous):
            alert = existing.pop((ts.date(), kind), None)
            if alert is None:
                alert = Alert(device_id=device.id, kind=kind, ts=ts)
                db.add(alert)
            if kind in reset or alert.limit != limit:
                alert.acknowledged = False
            alert.limit, alert.value = limit, value
        previous = total
    for obsolete in existing.values():
        db.delete(obsolete)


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
    budget = db.get(CostBudget, device.owner_id)
    today = energy_today_wh(db, device, now) if budget or cfg.energy_limit_wh else 0
    for kind, value, limit in breaches(cfg, budget, reading.power, today):
        alert = db.scalar(select(Alert).where(
            Alert.device_id == device.id, Alert.kind == kind,
            Alert.ts >= now.replace(hour=0, minute=0, second=0, microsecond=0),
        ))
        if alert is None:
            db.add(Alert(device_id=device.id, ts=now, kind=kind, value=value, limit=limit))
            raised.append(kind)
        else:
            alert.value = max(value, alert.value)

    db.commit()
    return reading, raised
