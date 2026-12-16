from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas, services
from ..db import get_db
from ..models import Device, Reading, User, utcnow
from ..security import current_user, device_from_key, new_api_key

router = APIRouter(prefix="/api", tags=["devices"])


def device_out(d: Device) -> schemas.DeviceOut:
    return schemas.DeviceOut(
        id=d.id, name=d.name, created_at=d.created_at, last_seen=d.last_seen,
        total_energy_wh=round(d.total_energy_wh, 4), online=services.is_online(d),
    )


def owned_device(device_id: int, user: User, db: Session) -> Device:
    """Authorization: owners see their devices, admins see all."""
    d = db.get(Device, device_id)
    if d is None or (d.owner_id != user.id and user.role != "admin"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found.")
    return d


@router.post("/devices", response_model=schemas.DeviceCreated, status_code=201)
def create_device(body: schemas.DeviceCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    key, key_hash = new_api_key()
    d = Device(owner_id=user.id, name=body.name.strip(), api_key_hash=key_hash)
    db.add(d)
    db.commit()
    return schemas.DeviceCreated(**device_out(d).model_dump(), api_key=key)


@router.get("/devices", response_model=list[schemas.DeviceOut])
def list_devices(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Device).order_by(Device.id)
    if user.role != "admin":
        q = q.where(Device.owner_id == user.id)
    return [device_out(d) for d in db.scalars(q)]


@router.delete("/devices/{device_id}", status_code=204)
def delete_device(device_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned_device(device_id, user, db))
    db.commit()


@router.post("/readings", response_model=schemas.IngestOut, status_code=201, summary="ESP32 posts a reading")
def post_reading(body: schemas.ReadingIn, device: Device = Depends(device_from_key), db: Session = Depends(get_db)):
    reading, raised = services.ingest_reading(db, device, body.voltage, body.current)
    return schemas.IngestOut(power=reading.power, energy_wh=reading.energy_wh, alerts_raised=raised)


@router.get("/devices/{device_id}/latest", response_model=schemas.LatestOut)
def latest(device_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = owned_device(device_id, user, db)
    cfg = services.get_settings(db, d.owner_id)
    last = db.scalar(select(Reading).where(Reading.device_id == d.id).order_by(Reading.ts.desc()).limit(1))
    today = services.energy_today_wh(db, d)
    from ..models import Alert
    open_alerts = len(db.scalars(select(Alert.id).where(Alert.device_id == d.id, Alert.ts >= utcnow().replace(hour=0, minute=0, second=0, microsecond=0), Alert.acknowledged.is_(False))).all())
    return schemas.LatestOut(
        device=device_out(d), reading=last, energy_today_wh=round(today, 4),
        cost_today=services.cost(today, cfg.tariff_per_kwh),
        cost_total=services.cost(d.total_energy_wh, cfg.tariff_per_kwh),
        currency=cfg.currency, active_alerts=open_alerts,
    )


@router.get("/devices/{device_id}/readings", response_model=list[schemas.ReadingOut])
def history(
    device_id: int,
    start: datetime | None = Query(None, alias="from"),
    end: datetime | None = Query(None, alias="to"),
    max_points: int = Query(400, ge=10, le=5000),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    d = owned_device(device_id, user, db)
    def as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    end = as_utc(end or utcnow())
    start = as_utc(start or end - timedelta(hours=1))
    if start > end:
        raise HTTPException(422, "Start time must precede end time.")
    rows = db.scalars(
        select(Reading).where(Reading.device_id == d.id, Reading.ts >= start, Reading.ts <= end).order_by(Reading.ts)
    ).all()
    if len(rows) > max_points:  # thin out long ranges so charts stay light
        last = len(rows) - 1
        rows = [rows[i * last // (max_points - 1)] for i in range(max_points)]
    return rows
