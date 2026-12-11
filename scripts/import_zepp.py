"""Imports a weight history exported from Zepp Life (scripts/zepp_export.js) into the database.

    python -m scripts.import_zepp zepp-weights.json data/miscale.db --profile Alex

The profile must already exist. Only the weight, the impedance and the time are taken from
Zepp; the body composition is computed again with the dashboard's own formulas, so old and
new weigh-ins are comparable. Running it twice does not duplicate anything.

`--member` picks a family member of the Zepp account by its id (the export prints them);
the default, -1, is the account owner.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import zepp  # noqa: E402
from app.db import DB  # noqa: E402


def main():
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("file", help="zepp-weights.json written by scripts/zepp_export.js")
    args.add_argument("db", help="the dashboard's database, e.g. data/miscale.db")
    args.add_argument("--profile", required=True, help="name or id of the profile that gets the weigh-ins")
    args.add_argument("--member", default="-1", help="Zepp family member id (default: -1, the account owner)")
    a = args.parse_args()

    records = json.loads(Path(a.file).read_text(encoding="utf-8"))["records"]
    if a.member not in records:
        sys.exit(f"member {a.member} is not in the file (members: {', '.join(records)})")
    db = DB(a.db)
    profile = zepp.find_profile(db, a.profile)
    if not profile:
        names = ", ".join(p["name"] for p in db.profiles()) or "none yet, create one in the dashboard first"
        sys.exit(f"profile {a.profile!r} not found (profiles: {names})")
    added = zepp.store(db, profile["id"], records[a.member])
    print(f"{added} weigh-ins imported, {len(records[a.member]) - added} skipped (already there or not usable)")


if __name__ == "__main__":
    main()
