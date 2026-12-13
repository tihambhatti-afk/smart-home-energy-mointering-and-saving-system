#!/usr/bin/env python3
"""Software stand-in for the ESP32: posts realistic 12 V DC load readings.

Usage:  python tools/simulator.py --url http://localhost:8000 --key dev_xxx --interval 2
Add --spike to push the load above a typical power limit now and then (to demo alerts).
"""
import argparse
import json
import math
import random
import time
import urllib.error
import urllib.request


def post(url, key, payload):
    req = urllib.request.Request(
        url.rstrip("/") + "/api/readings", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "X-API-Key": key}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--key", required=True)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--spike", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    while True:
        t = time.time() - t0
        current = 0.9 + 0.5 * math.sin(t / 30) + random.gauss(0, 0.02)  # slow load swing
        if a.spike and int(t) % 90 > 75:
            current += 1.5
        voltage = 12.0 - 0.15 * current + random.gauss(0, 0.01)  # supply sag under load
        payload = {"voltage": round(max(voltage, 0), 3), "current": round(max(current, 0), 3)}
        try:
            res = post(a.url, a.key, payload)
            print(f"{payload} -> {res}")
        except (urllib.error.URLError, TimeoutError) as e:
            print("send failed, will retry:", e)
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
