import json
import logging
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException

from .adapters.port import EnginePort
from .models import response
from pydantic import ValidationError

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, state TEXT, rev INTEGER, active INTEGER UNIQUE);
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,run TEXT REFERENCES runs,owner TEXT,role TEXT,source TEXT,active INTEGER,seq INTEGER DEFAULT 0, UNIQUE(run,owner,role,source,active));
CREATE TABLE IF NOT EXISTS commands(id INTEGER PRIMARY KEY,run TEXT REFERENCES runs,sid TEXT REFERENCES sessions,event TEXT,body TEXT,reply TEXT,at TEXT,story TEXT,prior INTEGER REFERENCES commands,UNIQUE(run,sid,event));
CREATE TABLE IF NOT EXISTS timeline(seq INTEGER PRIMARY KEY,cmd INTEGER REFERENCES commands,ordinal INTEGER,data TEXT);
CREATE TABLE IF NOT EXISTS resolutions(run TEXT REFERENCES runs,ord TEXT CHECK(ord='BOL-104'),cmd INTEGER UNIQUE REFERENCES commands,receipt TEXT,refund INTEGER NOT NULL CHECK(refund BETWEEN 0 AND 48000),retained INTEGER NOT NULL CHECK(retained>=0 AND refund+retained=48000),PRIMARY KEY(run,ord),UNIQUE(run,ord,refund)) STRICT;
CREATE TABLE IF NOT EXISTS refunds(run TEXT,ord TEXT,amount INTEGER CHECK(amount>0),PRIMARY KEY(run,ord),FOREIGN KEY(run,ord,amount) REFERENCES resolutions(run,ord,refund));
CREATE TABLE IF NOT EXISTS reviews(run TEXT REFERENCES runs,data TEXT,context TEXT,at TEXT,UNIQUE(run,data));
"""


def uid():
    return uuid4().hex


def dump(x):
    return json.dumps(x, sort_keys=True, allow_nan=False)


def require(condition, code=409):
    if not condition:
        raise HTTPException(code, "Invalid or outdated request")


class Ledger:
    def __init__(self, path, engine: EnginePort, clock=time.time):
        self.path, self.engine, self.clock = path, engine, clock
        with self.db() as db:
            db.executescript(SCHEMA)
        with self.db(True) as db:
            if not db.execute("SELECT 1 FROM runs WHERE active=1").fetchone():
                self.start(db, 0)

    @contextmanager
    def db(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def start(self, db, rev):
        run = uid()
        state = self.engine.initial_state(run, now_s=int(self.clock()))
        db.execute("UPDATE sessions SET active=NULL WHERE active=1")
        db.execute("UPDATE runs SET active=NULL WHERE active=1")
        db.execute("INSERT INTO runs VALUES(?,?,?,1)", (run, dump(state), rev + 1))
        return run

    def current(self, db, run=None, rev=None):
        r = db.execute("SELECT * FROM runs WHERE active=1").fetchone()
        require((run is None or r["id"] == run) and (rev is None or r["rev"] == rev))
        return r

    def project(self):
        with self.db() as db:
            r = self.current(db)
            now = int(self.clock())
            view = self.engine.project_case(json.loads(r["state"]), now_s=now)
            rows = db.execute(
                "SELECT seq,data,cmd,ordinal,at FROM timeline JOIN commands ON cmd=commands.id WHERE run=? ORDER BY seq",
                (r["id"],),
            )
            return dict(
                case=view,
                timeline=[
                    dict(
                        json.loads(e["data"]),
                        sequence=e["seq"],
                        event_id=str(e["cmd"]),
                        ordinal=e["ordinal"],
                        at=e["at"],
                    )
                    for e in rows
                ],
                server_now_s=now,
                revision=r["rev"],
            )

    def bind(self, db, run, owner, role, source):
        self.current(db, run)
        args = (run, owner, role, source)
        row = db.execute(
            "SELECT id FROM sessions WHERE run=? AND owner=? AND role=? AND source=? AND active=1",
            args,
        ).fetchone()
        if row and source != "voice":
            return row[0]
        if source == "voice":
            db.execute(
                "UPDATE sessions SET active=NULL WHERE source='voice' AND active=1"
            )
        sid = uid()
        db.execute("INSERT INTO sessions VALUES(?,?,?,?,?,1,0)", (sid, *args))
        return sid

    def dispatch(
        self,
        role,
        action,
        payload,
        *,
        owner=None,
        run=None,
        rev=None,
        sid=None,
        event=None,
    ):
        with self.db(True) as db:
            source = (
                ("synthetic" if role == "presenter" else "manual") if owner else "voice"
            )
            if owner:
                require(run and event and rev is not None)
                sid = self.bind(db, run, owner, role, source)
            session = db.execute(
                "SELECT * FROM sessions WHERE id=? AND role=? AND source=? AND active=1",
                (sid, role, source),
            ).fetchone()
            require(session, 403)
            run = session["run"]
            r = self.current(db, run)
            body = dump(dict(action=action, payload=payload))
            if event:
                old = db.execute(
                    "SELECT * FROM commands WHERE sid=? AND event=?", (sid, event)
                ).fetchone()
                if old:
                    require(old["body"] == body)
                    return json.loads(old["reply"])
            else:
                event = "auto-" + uid()
                if action == "save_fact" and payload["field"] != "context":
                    last = db.execute(
                        """SELECT c.* FROM commands c JOIN sessions s ON s.id=c.sid
                           WHERE c.run=? AND s.role=? AND json_extract(body,'$.payload.field')=?
                           AND json_extract(reply,'$.status')!='REJECTED' ORDER BY c.id DESC LIMIT 1""",
                        (run, role, payload["field"]),
                    ).fetchone()
                    if last and last["sid"] == sid and last["body"] == body:
                        return json.loads(last["reply"])
            if rev is not None:
                require(r["rev"] == rev)
            # Ordered provider references are enabled only by an authenticated upstream.
            if event.startswith("seq:"):
                n = event[4:]
                require(n.isdecimal() and len(n) < 18 and int(n) > session["seq"])
                db.execute("UPDATE sessions SET seq=? WHERE id=?", (int(n), sid))
            if action == "confirm_choice":
                require(
                    not db.execute(
                        "SELECT 1 FROM reviews WHERE run=? AND json_extract(data,'$.summary')='Settlement blocked'",
                        (run,),
                    ).fetchone(),
                    503,
                )
            now = int(self.clock())
            at = datetime.fromtimestamp(now, UTC).isoformat()
            command = dict(
                run_id=run,
                session_id=sid,
                event_id=event,
                role=role,
                source=source,
                action=action,
                payload=payload,
            )
            result = self.engine.apply_command(
                json.loads(r["state"]), command, now_s=now
            )
            try:
                reply = response.validate_python(result["reply"]).model_dump()
            except ValidationError:
                raise HTTPException(502, "Invalid engine response") from None
            if role in ("restaurant", "rider"):
                require(
                    reply["offer"] is None
                    and reply["receipt"] is None
                    and not result["resolution"],
                    502,
                )
            view = self.engine.project_case(result["state"], now_s=now)
            prior = None
            if (
                action == "save_fact"
                and payload["field"] != "context"
                and reply["status"] != "REJECTED"
            ):
                row = db.execute(
                    """SELECT c.id FROM commands c JOIN sessions s ON c.sid=s.id
     WHERE c.run=? AND s.role=? AND json_extract(body,'$.payload.field')=?
     AND json_extract(reply,'$.status')!='REJECTED' ORDER BY c.id DESC LIMIT 1""",
                    (run, role, payload["field"]),
                ).fetchone()
                if row:
                    prior = row[0]
            cmd = db.execute(
                "INSERT INTO commands(run,sid,event,body,reply,at,story,prior) VALUES(?,?,?,?,?,?,?,?)",
                (run, sid, event, body, dump(reply), at, view["story_time"], prior),
            ).lastrowid
            for i, e in enumerate(result["events"]):
                safe = {
                    k: e[k] for k in ("kind", "summary", "story_time", "role", "source")
                }
                db.execute(
                    "INSERT INTO timeline(cmd,ordinal,data) VALUES(?,?,?)",
                    (cmd, i, dump(safe)),
                )
            if receipt := result["resolution"]:
                require(
                    role == "customer"
                    and action == "confirm_choice"
                    and receipt == reply["receipt"]
                    and receipt["simulated"] is True,
                    502,
                )
                refund, retained = receipt["refund_paise"], receipt["retained_paise"]
                require(type(refund) is int and type(retained) is int, 502)
                try:
                    db.execute(
                        "INSERT INTO resolutions VALUES(?,?,?,?,?,?)",
                        (
                            run,
                            receipt["order_id"],
                            cmd,
                            dump(receipt),
                            refund,
                            retained,
                        ),
                    )
                except sqlite3.IntegrityError:
                    db.rollback()
                    db.execute("BEGIN IMMEDIATE")
                    db.execute(
                        "INSERT OR IGNORE INTO reviews VALUES(?,?,?,?)",
                        (
                            run,
                            dump(
                                {
                                    "reason": "TOOL_FAILURE",
                                    "summary": "Settlement blocked",
                                    "open_question": "Check totals",
                                }
                            ),
                            r["state"],
                            at,
                        ),
                    )
                    db.commit()
                    raise HTTPException(503, "Settlement blocked for review") from None
                if refund:
                    db.execute(
                        "INSERT INTO refunds VALUES(?,?,?)",
                        (run, receipt["order_id"], refund),
                    )
            if result["review"]:
                db.execute(
                    "INSERT OR IGNORE INTO reviews VALUES(?,?,?,?)",
                    (run, dump(result["review"]), dump(view), at),
                )
            db.execute(
                "UPDATE runs SET state=?,rev=rev+1 WHERE id=?",
                (dump(result["state"]), run),
            )
        logging.getLogger("uvicorn.error").info(
            dump(
                dict(
                    request_id=uid(),
                    role=role,
                    run=run,
                    event=cmd,
                    outcome=reply["status"],
                )
            )
        )
        return reply
