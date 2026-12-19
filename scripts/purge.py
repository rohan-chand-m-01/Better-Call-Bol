import os
import sqlite3
import sys

from dotenv import load_dotenv

load_dotenv()
if sys.argv[1:] not in [["fixture", "--confirm"], ["real", "--confirm"]]:
    raise SystemExit("Stop both servers. Specify fixture or real and --confirm")
path = (
    ".runtime/fixture.sqlite"
    if sys.argv[1] == "fixture"
    else os.environ.get("DATABASE_PATH") or ".runtime/bol.sqlite"
)
with sqlite3.connect(path) as db:
    db.execute("PRAGMA secure_delete=ON")
    for table in (
        "refunds",
        "resolutions",
        "reviews",
        "timeline",
        "commands",
        "sessions",
        "runs",
    ):
        db.execute("DELETE FROM " + table)
db.close()
