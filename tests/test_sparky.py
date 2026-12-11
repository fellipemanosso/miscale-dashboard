import asyncio
from datetime import datetime

import pytest

from app import sparky

DAY = int(datetime(2026, 12, 7, 7, 30).timestamp())


def record(at, muscle=56.05, kind=0, **extra):
    summary = {"weight": 82.15, "fatRate": 28.1, "muscleRate": muscle, "bodyWaterRate": 49.3,
               "boneMass": 3.0, "metabolism": 1610.0, **extra}
    return {"generatedTime": at, "weightType": kind, "summary": summary}


def test_newest_weigh_in_with_composition_wins_each_day():
    records = [record(DAY + 3600, muscle=56.2), record(DAY), record(DAY + 7200, muscle=None, boneMass=None,
                                                                    bodyWaterRate=None, metabolism=None),
               record(DAY - 86400 * 3, kind=3), record(DAY - 86400)]
    assert sparky.check_ins(records) == [
        ("2026-12-06", DAY - 86400, {"muscle_mass_kg": 56.05, "body_water_percentage": 49.3,
                                     "bone_mass_kg": 3.0, "bmr": 1610.0}),
        ("2026-12-07", DAY + 3600, {"muscle_mass_kg": 56.2, "body_water_percentage": 49.3,
                                    "bone_mass_kg": 3.0, "bmr": 1610.0}),
    ]
    assert [d for d, _, _ in sparky.check_ins(records, after=DAY)] == ["2026-12-07"]


def test_sync_resumes_after_a_failure(tmp_path, monkeypatch):
    marker = tmp_path / "sparky_sent"
    records = [record(DAY - 86400 * i) for i in range(3)]
    sent = []

    def post(day, values):
        if day == "2026-12-07" and not sent[-1:] == ["retry"]:
            raise OSError("down")
        sent.append(day)

    monkeypatch.setattr(sparky, "fetch_since", lambda after: records)
    monkeypatch.setattr(sparky, "post", post)
    monkeypatch.setattr(sparky, "PAUSE", 0)
    with pytest.raises(OSError):
        asyncio.run(sparky.sync(marker))
    assert sent == ["2026-12-05", "2026-12-06"] and marker.read_text() == str(DAY - 86400)
    sent.append("retry")
    assert asyncio.run(sparky.sync(marker)) == 1
    assert sent[-1] == "2026-12-07" and asyncio.run(sparky.sync(marker)) == 0
