import pytest


@pytest.mark.parametrize("late", [True, False])
def test_real_trace(real, late):
    real.golden(late)


@pytest.mark.parametrize("change,valid", [(2, True), (3, False)])
def test_shift(real, change, valid):
    q = real.guide()
    for i in range(1, change + 1):
        real.fact("travel_minutes", str(8 + i), "rider")
    view = real.view()["case"]
    assert (
        (view["current_offer"] or {}).get("offer_id") == q
        if valid
        else view["current_offer"] is None
    )
    assert (
        next(o for o in view["options"] if o["choice"] == "OMIT_STARTER")["eligible"]
        == valid
    )


def test_expiry(real):
    real.guide()
    real.now += 119
    assert real.view()["case"]["current_offer"]
    real.now += 1
    assert not real.view()["case"]["current_offer"]
    assert real.view()["case"]["story_time"] == "12:46"


def test_freshness(real):
    real.guide()
    for _ in range(2):
        real.demo("advance", minutes=5)
    assert not any(f["stale"] for f in real.view()["case"]["roles"]["restaurant"])
    real.demo("advance", minutes=1)
    assert any(f["stale"] for f in real.view()["case"]["roles"]["restaurant"])


@pytest.mark.parametrize(
    "role,field,value",
    [
        ("rider", "safely_stopped", "false"),
        ("restaurant", "pickup", "COLLECTED"),
        ("customer", "must_have", "starter"),
    ],
)
def test_correction(real, role, field, value):
    q = real.guide()
    real.fact(field, value, role)
    real.send(
        "confirm_choice", offer_id=q, choice="OMIT_STARTER", intent="explicit_choice"
    )
    assert not real.count("resolutions")
