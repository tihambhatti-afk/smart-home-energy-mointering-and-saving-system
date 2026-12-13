# Test Report

## 1. Automated tests (`pytest -v`, run in CI on every push)
| Area | Tests |
|---|---|
| Auth | register, duplicate email, login, wrong password, input validation, protected routes |
| Device ingest | missing/invalid key rejected, P=VxI, range validation |
| Energy and cost | time integration (10 W x 30 s), tariff cost |
| Alerts | power threshold, single open alert, re-alert after dismiss, daily energy threshold |
| Authorization | cross-user isolation, admin-only routes, role change, delete user |
| History | time range, thinning to `max_points`, UTC timestamps |

Result: **13 passed**.

## 2. Hardware calibration (fill in during the lab)
Compare the dashboard with a reference multimeter at three or more loads.
| Load | Ref V | Ref A | Ref W | Dashboard V | Dashboard A | Dashboard W | Error % (W) |
|---|---|---|---|---|---|---|---|
| Low |  |  |  |  |  |  |  |
| Medium |  |  |  |  |  |  |  |
| High |  |  |  |  |  |  |  |

Error % = (dashboard - reference) / reference x 100. Adjust `VOLTAGE_GAIN`/`CURRENT_GAIN` in the firmware and retest. Report the observed error honestly.

## 3. Manual scenarios
| Scenario | Expected | Result |
|---|---|---|
| Unplug ESP32 | Status turns Offline within 15 s, gauge shows `--` |  |
| Drop Wi-Fi then restore | Readings resume without reboot |  |
| Exceed power limit | Red banner appears; dismiss clears it |  |
| 24-hour run | Range "24 hours" shows continuous history |  |
