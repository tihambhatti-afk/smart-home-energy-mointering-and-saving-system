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

On Windows PowerShell with Python 3.12 installed:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

On macOS or Linux, use `.venv/bin/python` for the last two commands. Open
http://localhost:8000 for the dashboard and http://localhost:8000/docs for the API.
Register an account to use the dashboard. The app creates a local SQLite database at startup.

Run the tests with `.\.venv\Scripts\python.exe -m pytest -v` in PowerShell.
To run the app with Postgres, use `docker compose up --build`.

## Built-in demo

Sign in and open the live dashboard. Accounts without hardware automatically see
**Demo device (simulated)**. You can also select it from the device menu. The browser
generates sample history and updates the gauge and costs every three seconds.
Use **Add demo device** to simulate another load. Demo names are stored per account
in this browser. Demo alerts are calculated locally. Use **Add device** for
an ESP32 or a simulator that sends readings to the API.

## Alerts and presets

Save a price per kWh and any combination of peak power (W), daily energy (Wh)
and daily cost limits. A blank limit disables that check. One rule applies across
the account. Enter a preset name when saving to keep a copy in this browser.
Select a preset and save to activate it.

History shows the newest 30 matches across devices under the current rules.
Saving recalculates history, removing entries that no longer qualify. Save once
after upgrading to evaluate older readings. Dismissal silences that device and
limit for the rest of the UTC day. The next day can trigger a fresh alert.

## Send simulated readings to the database

1. Sign in to the dashboard you want to use, click **Add device**, and copy the new device key. The dashboard shows it once.
2. In a separate PowerShell terminal, enter the key and send a single reading to verify the connection.

   ```powershell
   $env:SIMULATOR_DEVICE_KEY = Read-Host 'Device API key'
   .\.venv\Scripts\python.exe tools/simulator.py --url http://localhost:8000 --once
   ```

   For the deployed app, replace the URL with `https://smart-energy-monitor-production.up.railway.app`.
   Use a key created on that same dashboard. An HTTP 401 response means the API rejected the key.
3. Remove `--once` to send a reading every two seconds. Keep the terminal open while watching the selected device on the dashboard. Add `--spike` and set a power limit under **Tariff and limits** to demo alerts.

The simulator uses Python's standard library and can run with any Python 3.12 installation.

### Keep the simulator running on Railway

The web service serves the dashboard and accepts readings. For continuous simulated
readings, deploy this repo as a separate Railway service with start command
`python tools/simulator.py`. Set `SIMULATOR_URL` to the web service's base URL and
`SIMULATOR_DEVICE_KEY` to the key for the device you created there. The simulator
service needs no public domain. [Railway start command docs](https://docs.railway.com/deployments/start-command)

## Deploy to a live server (Render, free tier)

1. Push this folder to a new GitHub repo.
2. On render.com: **New > Blueprint**, select the repo. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` when asked.
3. After the build, open your `https://<name>.onrender.com` URL. Add a device and copy its key.
4. Flash the ESP32: copy `firmware/esp32_energy_monitor/config.h.example` to `config.h`, set Wi-Fi, `SERVER_HOST` and `API_KEY`, and upload with the Arduino IDE (install the *Adafruit INA219* library).

Free instances can sleep when idle, so open the URL a minute before a demo.

## Security notes

Passwords are PBKDF2-SHA256 salted; JWTs expire; device keys are stored as SHA-256 hashes; users only access their own devices (admins can see all); Wi-Fi credentials live only in the git-ignored `config.h`. Set a strong `SECRET_KEY` in production.

## Docs

`docs/DESIGN.md` (diagrams, ER model, API table) | `docs/TEST_REPORT.md` (automated tests and calibration against a reference meter).
