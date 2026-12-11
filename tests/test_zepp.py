from datetime import datetime

from app import zepp
from app.db import DB

AT = int(datetime(2026, 10, 12, 7, 30).timestamp())


def record(at, weight, impedance=0, device="0C9541FFFE14A8E7", kind=0):
    return {"generatedTime": at, "weightType": kind, "deviceId": device,
            "summary": {"weight": weight, "impedance": impedance}}


def setup():
    db = DB(":memory:")
    return db, db.save_profile({"name": "Alex", "height_cm": 178, "birth": "1990-01-01", "male": True})


def test_record_becomes_a_measurement():
    m = zepp.measurement(record(AT, 81.4, 478))
    assert m == {"measured_at": "2026-10-12T07:30:00", "weight_kg": 81.4, "impedance": 478,
                 "address": "0C:95:41:14:A8:E7"}
    # Typed into the app: no scale and no impedance.
    assert zepp.measurement(record(AT, 88, device=None, kind=2)) == {
        "measured_at": "2026-10-12T07:30:00", "weight_kg": 88.0, "impedance": None, "address": None}
    assert zepp.measurement(record(AT, 1.0, kind=3)) is None


def test_store_is_idempotent_and_computes_body_composition():
    db, pid = setup()
    records = [record(AT, 81.4, 478), record(AT + 86400, 81.0)]
    assert zepp.store(db, pid, records) == 2
    assert zepp.store(db, pid, records) == 0
    newest, oldest = db.list(pid)
    assert oldest["metrics"]["body_fat"] > 0
    assert "body_fat" not in newest["metrics"] and newest["metrics"]["bmi"] > 0


def test_weigh_in_already_saved_by_the_scanner_is_not_added_again():
    db, pid = setup()
    # The scanner stamps the server's time, a little off from the scale's.
    db.insert({"measured_at": "2026-10-12T07:31:10", "weight_kg": 81.4, "impedance": 478, "profile_id": pid})
    assert zepp.store(db, pid, [record(AT, 81.4, 478), record(AT + 3600, 81.4, 478)]) == 1
    assert len(db.list(pid)) == 2
