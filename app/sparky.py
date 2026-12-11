"""Optional push of the body composition measured in Zepp Life to a SparkyFitness server.

SparkyFitness gets weight and body fat from Apple Health or Health Connect, which have no
place for muscle, body water or bone mass. This fills them into its daily check-in from the
Zepp Life cloud records, using Zepp's own numbers so they match the app. It rides on the
Zepp Life sync (app/zepp.py) and needs it configured.

- MISCALE_SPARKY_URL: the SparkyFitness address, e.g. https://fitness.example.com
- MISCALE_SPARKY_API_KEY: an API key of the user who gets the values (Settings → API Keys).
"""

import asyncio
import json
import os
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from . import zepp

URL = os.environ.get("MISCALE_SPARKY_URL", "").rstrip("/")
KEY = os.environ.get("MISCALE_SPARKY_API_KEY", "")
# Zepp summary field -> SparkyFitness check-in column. Despite its name, Zepp's muscleRate is a mass in kg.
FIELDS = {"muscleRate": "muscle_mass_kg", "bodyWaterRate": "body_water_percentage",
          "boneMass": "bone_mass_kg", "metabolism": "bmr"}
PAUSE = 0.3   # seconds between requests: SparkyFitness's nginx allows 5 per second


def enabled() -> bool:
    return bool(URL and KEY)


def check_ins(records: list[dict], after: int = 0) -> list[tuple[str, int, dict]]:
    """(day, time of the weigh-in, check-in fields) for the records newer than `after`, oldest day first.

    SparkyFitness keeps one check-in per day, so a day with several weigh-ins gets the newest
    one that has body composition.
    """
    days = {}
    for record in sorted(records, key=lambda r: r.get("generatedTime") or 0):
        at = record.get("generatedTime") or 0
        summary = record.get("summary") or {}
        values = {column: round(float(summary[key]), 2) for key, column in FIELDS.items() if summary.get(key)}
        # weightType 3 carries broken values (see zepp.measurement).
        if at > after and values and record.get("weightType") != 3:
            days[datetime.fromtimestamp(at).date().isoformat()] = (at, values)
    return [(day, at, values) for day, (at, values) in days.items()]


def fetch_since(after: int) -> list[dict]:
    """The Zepp records back to `after`, paging from now (the last page may hold older ones)."""
    records, to = [], int(time.time())
    while to > 0:
        items, following = zepp.fetch(to)
        records += items
        if not items or min(r.get("generatedTime") or 0 for r in items) <= after or not 0 < following < to:
            break
        to = following
    return records


def post(day: str, values: dict):
    req = urllib.request.Request(f"{URL}/api/measurements/check-in",
                                 data=json.dumps({"entry_date": day, **values}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
    urllib.request.urlopen(req, timeout=15).read()


async def sync(marker: Path) -> int:
    """Sends the days measured since the last run and returns how many. Raises OSError and zepp.Rejected.

    `marker` keeps the time of the last weigh-in sent, so the first run sends the whole history
    and a failure resumes where it stopped.
    """
    after = int(marker.read_text(encoding="utf-8")) if marker.exists() else 0
    records = await asyncio.to_thread(fetch_since, after)
    sent = 0
    for day, at, values in check_ins(records, after):
        if sent:
            await asyncio.sleep(PAUSE)
        await asyncio.to_thread(post, day, values)
        marker.write_text(str(at), encoding="utf-8")
        sent += 1
    return sent
