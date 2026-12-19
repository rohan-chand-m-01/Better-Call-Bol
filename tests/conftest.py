import secrets
import httpx
import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from backend.app.http_api import make
from backend.app.adapters import fixture


class Desk:
    def __init__(self, engine):
        self.now = 1800000000
        self.env = {
            k: secrets.token_hex()
            for k in [
                "PRESENTER_TOKEN",
                "BOLNA_API_KEY",
                *[
                    prefix + r + suffix
                    for r in ["CUSTOMER", "RESTAURANT", "RIDER"]
                    for prefix, suffix in [
                        ("BOLNA_", "_AGENT_ID"),
                        ("TOOL_SECRET_", ""),
                    ]
                ],
            ]
        }
        self.env.update(VOICE_MODE="live", ENGINE_MODE="real")

        def fake(url, **kwargs):
            self.request = kwargs
            assert url == "https://api.bolna.ai/web-call/session"
            return httpx.Response(
                200, json={"run_id": "sample"}, request=httpx.Request("POST", url)
            )

        app, tools = make(self.env, engine, lambda: self.now, fake)
        self.c = TestClient(app)
        self.tools = TestClient(tools)
        self.db = app.state.store
        self.login()

    def login(self):
        assert self.c.post(
            "/api/login", json={"token": self.env["PRESENTER_TOKEN"]}
        ).is_success

    def view(self):
        return self.c.get("/api/case").json()

    def body(self, **p):
        d = self.view()
        return dict(
            run_id=d["case"]["run_id"],
            revision=d["revision"],
            event_id=uuid4().hex,
            payload=p,
        )

    def send(self, action, role="customer", **p):
        path = (
            "demo/" + action if role == "presenter" else "manual/" + role + "/" + action
        )
        res = self.c.post("/api/" + path, json=self.body(**p))
        assert res.is_success, res.text
        return res.json()

    def fact(self, f, v, r="customer"):
        return self.send("save_fact", r, field=f, value=v)

    def demo(self, a, **p):
        return self.send(a, "presenter", **p)

    def guide(self):
        for f, v in fixture.TRACE:
            self.fact(f, v)
        self.demo("seed-partners")
        reply = self.send("get_options", mode="compare", choice="NONE")
        v = self.view()["case"]
        assert (v["story_time"], v["deadline_local"]) == ("12:46", "13:00")
        assert {x["choice"]: x["eta_local"] for x in v["options"]} == dict(
            KEEP_FULL="13:16", OMIT_STARTER="12:56", CANCEL_ALL=None
        )
        assert {o["choice"] for o in reply["offer"]["options"]} == {
            "OMIT_STARTER",
            "CANCEL_ALL",
        }
        return reply["offer"]["offer_id"]

    def count(self, table):
        with self.db.db() as db:
            return db.execute("SELECT count(*) FROM " + table).fetchone()[0]

    def golden(self, late):
        q = self.guide()
        p = dict(offer_id=q, choice="OMIT_STARTER", intent="explicit_choice")
        if late:
            self.demo("delay")
            r = self.send("confirm_choice", **p)
            assert r["status"] == "REQUOTE_REQUIRED" and r["needs_fresh_confirmation"]
            assert not self.count("refunds") and not r["receipt"]
            assert any(
                x["eta_local"] == "13:07" for x in self.view()["case"]["options"]
            )
            assert [x["choice"] for x in r["offer"]["options"]] == ["CANCEL_ALL"]
            p.update(offer_id=r["offer"]["offer_id"], choice="CANCEL_ALL")
            assert p["offer_id"] != q
        body = self.body(**p)
        path = "/api/manual/customer/confirm_choice"
        self.c.post(path, json=body)  # response lost
        r = self.c.post(path, json=body).json()
        assert r["status"] == "RESOLVED"
        assert (r["receipt"]["refund_paise"], r["receipt"]["retained_paise"]) == (
            (48000, 0) if late else (18000, 30000)
        )
        assert self.c.post(path, json=body).json() == r
        assert self.send("confirm_choice", **p)["receipt"] == r["receipt"]
        assert self.count("refunds") == self.count("resolutions") == 1
        return r


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return Desk(fixture)


@pytest.fixture
def real(tmp_path, monkeypatch):
    import os
    from dotenv import load_dotenv

    load_dotenv()
    assert os.getenv("ENGINE_MODE", "real") == "real", (
        "Integration requires ENGINE_MODE=real"
    )
    monkeypatch.chdir(tmp_path)
    return Desk(None)
