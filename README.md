# Watt Watch: Smart Home Energy Monitoring and Saving System

**Author:** Huzaifa Babar (BSEE26039) | Individual semester project

An ESP32 + INA219 sensor measures voltage and current of a safe low-voltage DC load and sends readings over HTTPS to a cloud API. A web dashboard shows live power, energy, cost, history and threshold alerts. **The prototype is low-voltage DC only and must never be connected to household mains.**

## Architecture

```
DC load -> INA219 -> ESP32 --HTTPS + X-API-Key--> FastAPI backend --> PostgreSQL
                                                        ^
                              Browser dashboard --JWT---+
```

| Layer | Technology |
|---|---|
| Firmware | Arduino C++ (ESP32, INA219), auto Wi-Fi reconnect |
| Backend / API | Python, FastAPI, SQLAlchemy, Swagger docs at `/docs` |
| Database | PostgreSQL (SQLite for local dev/tests) |
| Frontend | HTML/JS dashboard with Chart.js, served by the backend |
| Auth | JWT login, PBKDF2 password hashing, roles `user` / `admin`, per-device API keys (stored hashed) |
| Tests / CI | pytest (13 tests), GitHub Actions |
| Deploy | Docker, Render Blueprint (`render.yaml`) |

## Requirements coverage

FR-01/02 sensor + P=VxI (firmware, `services.ingest_reading`) | FR-03 Wh integration | FR-04 HTTPS transmit | FR-05 live view | FR-06 history + range filter | FR-07 tariff and cost | FR-08/09 power and daily-energy thresholds with dashboard banner | FR-10 online/offline status.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env   # then: export the variables, or set them in your shell
export ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD='ChangeMe123!'
uvicorn app.main:app --reload
```
Open http://localhost:8000 (dashboard) and http://localhost:8000/docs (API docs).

1. Create an account, click **Add device**, copy the API key (shown once).
2. No hardware yet? Run the simulator:
   `python tools/simulator.py --url http://localhost:8000 --key dev_XXXX --interval 2 --spike`
3. Under **Tariff and limits** set a price and a power limit to see alerts.

Run tests: `pytest -v`. Or full stack with Postgres: `docker compose up --build`.

## Deploy to a live server (Render, free tier)

1. Push this folder to a new GitHub repo.
2. On render.com: **New > Blueprint**, select the repo. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` when asked.
3. After the build, open your `https://<name>.onrender.com` URL. Add a device and copy its key.
4. Flash the ESP32: copy `firmware/esp32_energy_monitor/config.h.example` to `config.h`, set Wi-Fi, `SERVER_HOST` and `API_KEY`, and upload with the Arduino IDE (install the *Adafruit INA219* library).

Free instances sleep when idle, so open the URL a minute before a demo. Railway, Fly.io or any VPS with Docker works the same way.

## Security notes

Passwords are PBKDF2-SHA256 salted; JWTs expire; device keys are stored as SHA-256 hashes; users only access their own devices (admins can see all); Wi-Fi credentials live only in the git-ignored `config.h`. Set a strong `SECRET_KEY` in production.

## Docs

`docs/DESIGN.md` (diagrams, ER model, API table) | `docs/TEST_REPORT.md` (automated tests and calibration against a reference meter).
