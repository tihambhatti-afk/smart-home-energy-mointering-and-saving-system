from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from . import models  # noqa: F401  (register tables)
from .config import settings
from .db import Base, SessionLocal, engine
from .models import User, UserSettings
from .routers import admin, auth, devices, settings_alerts
from .security import hash_password


def seed_admin() -> None:
    if not (settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD):
        return
    with SessionLocal() as db:
        email = settings.ADMIN_EMAIL.lower()
        if db.scalar(select(User).where(User.email == email)) is None:
            u = User(email=email, password_hash=hash_password(settings.ADMIN_PASSWORD), role="admin")
            u.settings = UserSettings()
            db.add(u)
            db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    seed_admin()
    yield


app = FastAPI(
    title="Smart Home Energy Monitoring and Saving System",
    description="REST API for ESP32 energy monitors, user dashboards, tariffs and threshold alerts.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, devices.router, settings_alerts.router, admin.router):
    app.include_router(r)


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok"}


frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
