import os
import secrets
import sqlite3
import time
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import TypeAdapter, ValidationError

from .adapters.port import load
from .ledger import Ledger, require
from .models import DEMO, FIELDS, TOOLS, Login, Manual, Mint, Ref, Role


def make(env=None, engine=None, clock=time.time, post=httpx.post):
    env = os.environ if env is None else env
    mode = env.get("ENGINE_MODE", "real")
    voice = env.get("VOICE_MODE", "off") == "live"
    if mode == "fixture" and (
        voice or env.get("APP_ENV", "development") != "development"
    ):
        raise RuntimeError("Fixture requires offline development")
    path = Path(
        ".runtime/fixture.sqlite"
        if mode == "fixture"
        else env.get("DATABASE_PATH") or ".runtime/bol.sqlite"
    )
    if mode == "real" and path.resolve() == Path(".runtime/fixture.sqlite").resolve():
        raise RuntimeError("Reserved fixture database")
    engine = engine or load(mode)
    path.parent.mkdir(parents=True, exist_ok=True)
    store = Ledger(path, engine, clock)
    app, tools = [
        FastAPI(docs_url=None, redoc_url=None, openapi_url=None) for _ in range(2)
    ]
    app.state.store = store
    operators = {}
    token = env.get("PRESENTER_TOKEN", "")
    origins = env.get(
        "ALLOWED_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5173",
    ).split(",")
    secrets_by_role = {r: env.get("TOOL_SECRET_" + r.upper(), "") for r in FIELDS}

    def error(request, exc):
        return JSONResponse(
            {
                "detail": "Verification unavailable"
                if isinstance(exc, sqlite3.Error)
                else "Invalid input"
            },
            503 if isinstance(exc, sqlite3.Error) else 422,
        )

    for api in (app, tools):
        api.add_exception_handler(RequestValidationError, error)
        api.add_exception_handler(sqlite3.Error, error)
        api.get("/healthz")(lambda: {"ok": True})

    @app.middleware("http")
    async def private(request: Request, next_handler):
        if request.headers.get("origin") and request.headers["origin"] not in origins:
            return Response(status_code=403)
        if (
            request.method == "POST"
            and request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return Response(status_code=415)
        res = await next_handler(request)
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
            }
        )
        return res

    def operator(request):
        key = request.cookies.get("operator")
        require(operators.get(key, (0, None))[0] > clock(), 401)
        return operators[key][1]

    @app.post("/api/login")
    def login(body: Login, response: Response):
        require(
            len(token) >= 16
            and secrets.compare_digest(token.encode(), body.token.encode()),
            401,
        )
        key = secrets.token_urlsafe(32)
        operators[key] = (clock() + 14400, secrets.token_hex(16))
        response.set_cookie(
            "operator",
            key,
            httponly=True,
            samesite="strict",
            secure=False,
            max_age=14400,
        )
        return {"ok": True}

    @app.get("/api/operator")
    def session(request: Request):
        operator(request)
        return {"ok": True}

    @app.get("/api/case")
    def case():
        return dict(store.project(), engine_mode=mode)

    @app.post("/api/demo/{name}")
    def demo(name: str, b: Manual, request: Request):
        owner = operator(request)
        if name == "reset":
            require(not b.payload, 422)
            with store.db(True) as db:
                store.current(db, b.run_id, b.revision)
                return dict(run_id=store.start(db, b.revision))
        require(name in DEMO, 404)
        action, model = DEMO[name]
        return store.dispatch(
            "presenter",
            action,
            validate(model, b.payload),
            owner=owner,
            run=b.run_id,
            rev=b.revision,
            event=b.event_id,
        )

    def validate(model, data):
        try:
            return model.model_validate(data).model_dump()
        except ValidationError:
            raise HTTPException(422, "Invalid input") from None

    def check(role, action, data):
        require(role in FIELDS and action in TOOLS, 404)
        require(role == "customer" or action in ("save_fact", "request_human"), 403)
        p = validate(TOOLS[action], data)
        if action == "save_fact":
            require(p["field"] in ["context", *FIELDS[role].split()], 403)
        return p

    @app.post("/api/manual/{role}/{action}")
    def manual(role: Role, action: str, b: Manual, request: Request):
        owner = operator(request)
        return store.dispatch(
            role.value,
            action,
            check(role, action, b.payload),
            owner=owner,
            run=b.run_id,
            rev=b.revision,
            event=b.event_id,
        )

    def configured():
        require(
            voice
            and mode == "real"
            and all(len(s) >= 16 for s in secrets_by_role.values())
            and len(set([*secrets_by_role.values(), token])) == 4,
            503,
        )

    @app.post("/api/bolna/session/{role}")
    def mint(role: Role, b: Mint, request: Request):
        owner = operator(request)
        configured()
        agent, key = (
            env.get("BOLNA_" + role.upper() + "_AGENT_ID"),
            env.get("BOLNA_API_KEY"),
        )
        require(role in FIELDS and agent and key, 503)
        with store.db(True) as db:
            sid = store.bind(db, b.run_id, owner, role.value, "voice")
        try:
            res = post(
                "https://api.bolna.ai/web-call/session",
                headers={"Authorization": "Bearer " + key},
                json={
                    "agent_id": agent,
                    "user_data": {"session_ref": sid, "order_id": "BOL-104"},
                },
                timeout=8,
            )
            res.raise_for_status()
            return res.json()
        except (ValueError, httpx.HTTPError):
            with store.db(True) as db:
                db.execute("UPDATE sessions SET active=NULL WHERE id=?", (sid,))
            raise HTTPException(502, "Voice unavailable") from None

    @app.post("/api/end")
    def end(request: Request, b: Mint):
        owner = operator(request)
        with store.db(True) as db:
            db.execute(
                "UPDATE sessions SET active=NULL WHERE owner=? AND run=? AND source='voice'",
                (owner, b.run_id),
            )
        return {"ok": True}

    @tools.post("/tools/{action}")
    def tool(request: Request, action: str, b: dict):
        configured()
        header = request.headers.get("authorization", "").encode()
        matches = [
            r
            for r, s in secrets_by_role.items()
            if secrets.compare_digest(header, ("Bearer " + s).encode())
        ]
        require(len(matches) == 1, 401)
        role = matches[0]
        try:
            sid = TypeAdapter(Ref).validate_python(b.pop("session_ref", None))
            event = (
                TypeAdapter(Ref).validate_python(b.pop("event_ref"))
                if "event_ref" in b
                else None
            )
        except ValidationError:
            raise HTTPException(422, "Invalid reference") from None
        return store.dispatch(
            role, action, check(role, action, b), sid=sid, event=event
        )

    app.add_api_route("/tools/{action}", tool, methods=["POST"])
    if Path("frontend/dist").is_dir():
        app.mount("/", StaticFiles(directory="frontend/dist", html=True))
    return app, tools
