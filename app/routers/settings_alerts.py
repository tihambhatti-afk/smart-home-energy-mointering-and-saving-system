from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas, services
from ..db import get_db
from ..models import Alert, CostBudget, Device, User
from ..security import current_user

router = APIRouter(prefix="/api", tags=["settings & alerts"])


@router.get("/settings", response_model=schemas.SettingsIO)
def read_settings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = services.get_settings(db, user.id)
    db.commit()
    return schemas.SettingsIO(
        cost_limit=user.budget.daily_limit if user.budget else None,
        tariff_per_kwh=s.tariff_per_kwh, currency=s.currency,
        power_limit_w=s.power_limit_w, energy_limit_wh=s.energy_limit_wh,
    )


@router.put("/settings", response_model=schemas.SettingsIO)
def update_settings(body: schemas.SettingsIO, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = services.get_settings(db, user.id)
    reset = set()
    if (s.tariff_per_kwh, s.currency) != (body.tariff_per_kwh, body.currency.strip()):
        reset.add("cost")
    if "cost_limit" not in body.model_fields_set:
        body.cost_limit = user.budget.daily_limit if user.budget else None
    elif body.cost_limit is None:
        user.budget = None
    elif user.budget:
        user.budget.daily_limit = body.cost_limit
    else:
        user.budget = CostBudget(daily_limit=body.cost_limit)
    s.tariff_per_kwh, s.currency = body.tariff_per_kwh, body.currency.strip()
    s.power_limit_w, s.energy_limit_wh = body.power_limit_w, body.energy_limit_wh
    for device in db.scalars(select(Device).where(Device.owner_id == user.id).with_for_update()):
        services.rebuild_alerts(db, device, s, user.budget, reset)
    db.commit()
    return body


@router.get("/alerts", response_model=list[schemas.AlertOut])
def list_alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Alert).join(Device).order_by(Alert.ts.desc(), Alert.id.desc()).limit(30)
    if user.role != "admin":
        q = q.where(Device.owner_id == user.id)
    return db.scalars(q).all()


@router.post("/alerts/{alert_id}/ack", response_model=schemas.AlertOut)
def acknowledge(alert_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Alert, alert_id)
    if a is None or (a.device.owner_id != user.id and user.role != "admin"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found.")
    a.acknowledged = True
    db.commit()
    return a
