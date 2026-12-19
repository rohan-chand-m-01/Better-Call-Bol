from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.app.adapters import fixture
from backend.app.http_api import make


@pytest.mark.parametrize("late", [True, False])
def test_paths(desk, late):
    desk.golden(late)


def test_operator(desk):
    c = desk.c
    path = "/api/manual/customer/save_fact"
    b = desk.body(field="deadline_in_minutes", value="15")
    assert (
        c.post(path, json=b, headers={"Origin": "https://example.net"}).status_code
        == 403
    )
    assert c.post(path, json=b).json()["status"] == "NEEDS_READBACK"
    assert c.post(path, json=b).is_success
    assert (
        c.post(
            path, json={**b, "payload": dict(field="deadline_in_minutes", value="20")}
        ).status_code
        == 409
    )
    assert c.post(path, json={**b, "event_id": "older"}).status_code == 409
    c.cookies.clear()
    assert c.post(path, json=b).status_code == 401
    assert c.post("/api/demo/reset", json=b).status_code == 401


def test_transport(desk):
    d = desk

    def mint(r):
        res = d.c.post(
            "/api/bolna/session/" + r, json={"run_id": d.view()["case"]["run_id"]}
        )
        assert res.json() == {"run_id": "sample"}
        assert (
            d.request["json"]["agent_id"] == d.env["BOLNA_" + r.upper() + "_AGENT_ID"]
        )
        return d.request["json"]["user_data"]["session_ref"]

    def post(role, action, /, **payload):
        return d.tools.post(
            "/tools/" + action,
            json=dict(session_ref=sid, **payload),
            headers={"Authorization": "Bearer " + d.env["TOOL_SECRET_" + role.upper()]},
        )

    assert d.tools.get("/api/case").status_code == 404
    assert d.tools.post("/tools/save_fact", json={}).status_code == 401
    sid = "bad"
    p = dict(field="deadline_in_minutes", value="15")
    assert post("customer", "save_fact", **p).status_code == 403
    sid = mint("customer")
    assert (
        post("restaurant", "save_fact", field="context", value="read").status_code
        == 403
    )
    for bad in [
        dict(role="rider"),
        dict(refund_paise=999),
        dict(value=15),
        dict(value="personal story"),
    ]:
        assert post("customer", "save_fact", **(p | bad)).status_code == 422
    a = post("customer", "save_fact", event_ref="seq:2", **p)
    assert a.json()["status"] == "NEEDS_READBACK"
    assert post("customer", "save_fact", event_ref="seq:2", **p).json() == a.json()
    assert post("customer", "save_fact", event_ref="seq:1", **p).status_code == 409
    assert post("customer", "get_options", mode="compare", choice="NONE").is_success
    assert (
        post(
            "customer",
            "confirm_choice",
            offer_id="unknown",
            choice="NONE",
            intent="bare_yes",
        ).json()["status"]
        == "REJECTED"
    )
    for r in ["restaurant", "rider"]:
        next_id = mint(r)
        assert post("customer", "save_fact", **p).status_code == 403
        sid = next_id
        for a in ["get_options", "confirm_choice"]:
            assert post(r, a).status_code == 403
        assert (
            post(r, "save_fact", field="context", value="read").json()["receipt"]
            is None
        )
        assert sid not in str(d.view())
    for _ in range(2):
        assert post(
            "rider", "request_human", event_ref="review", reason="USER_REQUEST"
        ).is_success
    assert d.count("reviews") == 1
    d.demo("reset")
    assert post("rider", "save_fact", field="context", value="read").status_code == 403


def test_race(desk, monkeypatch):
    original = fixture.apply_command

    def scripted_choice(state, command, **kwargs):
        # Both competitors receive a valid fixed settlement frame if dispatched first.
        if (
            command["action"] == "confirm_choice"
            and command["payload"]["choice"] == "CANCEL_ALL"
        ):
            state = dict(state, step=9)
        return original(state, command, **kwargs)

    monkeypatch.setattr(fixture, "apply_command", scripted_choice)
    q = desk.guide()
    b = desk.body(offer_id=q, choice="OMIT_STARTER", intent="explicit_choice")

    def approve(i):
        return desk.c.post(
            "/api/manual/customer/confirm_choice",
            json=dict(
                b,
                event_id=str(i),
                payload=dict(
                    b["payload"], choice="CANCEL_ALL" if i == 2 else "OMIT_STARTER"
                ),
            ),
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(approve, [1, 2])) == [200, 409]
    assert desk.count("refunds") == 1
    with desk.db.db() as db:
        row = db.execute(
            "SELECT event,refund FROM commands JOIN resolutions ON commands.id=resolutions.cmd"
        ).fetchone()
        assert row["refund"] == {"1": 18000, "2": 48000}[row["event"]]
    desk.demo("reset")
    assert approve(3) == 409


def test_expiry(desk):
    desk.guide()
    before = desk.view()
    desk.now += 119
    assert desk.view()["case"]["current_offer"]
    desk.now += 1
    after = desk.view()
    assert not after["case"]["current_offer"]
    assert (
        after["revision"] == before["revision"]
        and after["case"]["story_time"] == "12:46"
    )


@pytest.mark.parametrize("amount", [0, 1])
def test_db_constraints(desk, monkeypatch, amount):
    q = desk.guide()
    before = desk.view()
    original = fixture.apply_command

    def modified(*args, **kw):
        out = original(*args, **kw)
        out["resolution"].update(
            choice="KEEP_FULL", refund_paise=amount, retained_paise=48000
        )
        return out

    monkeypatch.setattr(fixture, "apply_command", modified)
    res = desk.c.post(
        "/api/manual/customer/confirm_choice",
        json=desk.body(offer_id=q, choice="OMIT_STARTER", intent="explicit_choice"),
    )
    assert not desk.count("refunds")
    if amount:
        assert (
            res.status_code == 503
            and desk.view() == before
            and desk.count("reviews") == 1
        )
    else:
        assert res.is_success and desk.count("resolutions") == 1


def test_isolation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for flags in [dict(VOICE_MODE="live"), dict(APP_ENV="production")]:
        with pytest.raises(RuntimeError):
            make(dict(ENGINE_MODE="fixture", **flags))
    make(dict(ENGINE_MODE="fixture", DATABASE_PATH="real.db"))
    assert not (tmp_path / "real.db").exists()
