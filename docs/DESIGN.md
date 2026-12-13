# System Design

## Data flow
```mermaid
sequenceDiagram
  participant E as ESP32 + INA219
  participant A as FastAPI backend
  participant D as PostgreSQL
  participant U as Dashboard
  E->>A: POST /api/readings {voltage, current} + X-API-Key
  A->>A: power = V x I, integrate energy, check limits
  A->>D: store reading, update device, create alert if needed
  U->>A: GET /api/devices/{id}/latest and /readings (JWT, every 3 s)
  A-->>U: live values, cost, history, active alerts
```

## Entity-relationship model
```mermaid
erDiagram
  USERS ||--|| USER_SETTINGS : has
  USERS ||--o{ DEVICES : owns
  DEVICES ||--o{ READINGS : records
  DEVICES ||--o{ ALERTS : raises
  USERS { int id PK string email UK string password_hash string role }
  USER_SETTINGS { int user_id PK float tariff_per_kwh string currency float power_limit_w float energy_limit_wh }
  DEVICES { int id PK int owner_id FK string name string api_key_hash UK datetime last_seen float total_energy_wh }
  READINGS { int id PK int device_id FK datetime ts float voltage float current float power float energy_wh }
  ALERTS { int id PK int device_id FK datetime ts string kind float value float limit bool acknowledged }
```

## API
| Method and path | Auth | Purpose |
|---|---|---|
| POST `/api/auth/register`, `/api/auth/login` | none | Create account, get JWT |
| GET `/api/auth/me` | user | Current profile |
| POST/GET `/api/devices`, DELETE `/api/devices/{id}` | user | Manage devices (key returned once) |
| POST `/api/readings` | device key | ESP32 uploads a reading |
| GET `/api/devices/{id}/latest` | user | Live values, energy, cost, status |
| GET `/api/devices/{id}/readings?from&to&max_points` | user | History |
| GET/PUT `/api/settings` | user | Tariff, currency, thresholds |
| GET `/api/alerts`, POST `/api/alerts/{id}/ack` | user | Alert list, dismiss |
| GET `/api/admin/users`, PUT `.../role`, DELETE `.../{id}`, GET `/api/admin/stats` | admin | User management |
| GET `/api/health` | none | Liveness |

## Key rules
- Energy: `E += P x dt / 3600` (Wh) between consecutive readings; gaps over 60 s are not integrated, so an outage never invents energy.
- Cost: `kWh x tariff`. "Energy today" is measured from 00:00 UTC.
- Alerts: one open alert per device and kind until the user dismisses it, which avoids alert floods.
- Device is "online" if its last reading is under 15 s old (configurable).
