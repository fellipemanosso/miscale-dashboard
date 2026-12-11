"""Optional sync with the Zepp Life cloud, for people who keep weighing in with the app.

Zepp has no public API; this is the one its app uses, so it may change without notice.
The app token comes from a signed-in browser (the README explains how) and cannot be
renewed here: when Zepp stops accepting it, a new one has to be set.

- MISCALE_ZEPP_TOKEN + MISCALE_ZEPP_USER: the app token and the numeric account id.
- MISCALE_ZEPP_SECRET: lets the browser script send a fresh token when Zepp rejects the old one.
- MISCALE_ZEPP_PROFILE: name or id of the profile that gets the account owner's weigh-ins.
"""

import asyncio
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from .db import DB
from .session import Session, metrics_for

SECRET = os.environ.get("MISCALE_ZEPP_SECRET", "")
USER = os.environ.get("MISCALE_ZEPP_USER", "")
PROFILE = os.environ.get("MISCALE_ZEPP_PROFILE", "")
HOST = os.environ.get("MISCALE_ZEPP_HOST") or "api-mifit.zepp.com"
INTERVAL = float(os.environ.get("MISCALE_ZEPP_INTERVAL") or 15)   # minutes

# The token in use. One received through POST /api/zepp/token is kept in a file next to the
# database and wins over MISCALE_ZEPP_TOKEN, which only seeds it.
token = os.environ.get("MISCALE_ZEPP_TOKEN", "")


class Rejected(Exception):
    """Zepp answered 401: the token expired or was revoked."""


def enabled() -> bool:
    # With a secret, the token can arrive later from the browser (scripts/zepp_token.user.js).
    return bool(USER and PROFILE and (token or SECRET))


def load(path: Path):
    global token
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()


def set_token(path: Path, value: str):
    global token
    path.write_text(value, encoding="utf-8")
    path.chmod(0o600)
    token = value


def find_profile(db: DB, wanted: str) -> dict | None:
    return next((p for p in db.profiles()
                 if wanted == str(p["id"]) or wanted.casefold() == p["name"].casefold()), None)


def measurement(record: dict) -> dict | None:
    """One Zepp weight record as a measurement, or None if it is not a usable weigh-in."""
    summary = record.get("summary") or {}
    weight = summary.get("weight")
    # Weights typed into the app come with a weightType of 1 or 2 and no scale; 3 has broken values.
    if record.get("weightType") == 3 or not weight or not record.get("generatedTime"):
        return None
    impedance = int(summary.get("impedance") or 0)
    device = record.get("deviceId") or ""
    # Zepp stores the scale's address without colons, as 0C9541FFFE14A8E7 for 0C:95:41:14:A8:E7.
    if len(device) == 16 and device[6:10] == "FFFE":
        device = device[:6] + device[10:]
    return {
        "measured_at": datetime.fromtimestamp(record["generatedTime"]).isoformat(timespec="seconds"),
        "weight_kg": round(float(weight), 2),
        "impedance": impedance if 0 < impedance < 3000 else None,
        "address": ":".join(device[i:i + 2] for i in range(0, 12, 2)) if len(device) == 12 else device or None,
    }


def store(db: DB, profile_id: int, records: list[dict]) -> int:
    """Saves the records that are not in the database yet and returns how many there were.

    A weigh-in the Bluetooth scanner already saved has the server's time, not the scale's,
    so a record is a repeat when its weight matches one saved within the session window.
    """
    saved = [(datetime.fromisoformat(m["measured_at"]), m["weight_kg"]) for m in db.list(limit=1000000)]
    added = 0
    for record in records:
        m = measurement(record)
        if not m:
            continue
        when = datetime.fromisoformat(m["measured_at"])
        if any(abs(when - at) < Session.WINDOW and abs(m["weight_kg"] - kg) <= 0.1 for at, kg in saved):
            continue
        saved.append((when, m["weight_kg"]))
        db.insert({**m, "profile_id": profile_id,
                   "metrics": metrics_for(db, profile_id, m["weight_kg"], m["impedance"], m["measured_at"])})
        added += 1
    return added


def fetch(to: int) -> tuple[list[dict], int]:
    """The account owner's records up to `to` (newest first), and the time to ask for the next page."""
    req = urllib.request.Request(
        f"https://{HOST}/users/{USER}/members/-1/weightRecords?limit=200&toTime={to}",
        # Without the app name the endpoint answers 500.
        headers={"apptoken": token, "appname": "com.xiaomi.hm.health", "appplatform": "android_phone"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            data = json.load(res)
    except urllib.error.HTTPError as exc:
        raise (Rejected() if exc.code == 401 else exc) from exc
    return data.get("items") or [], int(data.get("next") or 0)


async def sync(db: DB, profile_id: int) -> int:
    """Brings the new weigh-ins, newest first, until a page has nothing new. Raises OSError."""
    total, to = 0, int(time.time())
    while to > 0:
        items, following = await asyncio.to_thread(fetch, to)
        added = store(db, profile_id, items)
        total += added
        if not added or not 0 < following < to:
            break
        to = following
    return total
