"""Post-integration transport checks. Speech interruption and silence need live verification."""

import pytest


def test_info_and_bare_yes(real):
    real.send("get_options", mode="info", choice="NONE")
    assert not real.count("resolutions")
    q = real.guide()
    r = real.send("confirm_choice", offer_id=q, intent="bare_yes", choice="NONE")
    assert r["status"] == "CLARIFY" and not real.count("resolutions")


def test_two_corrections_and_keep_full(real):
    real.guide()
    for t in ("13:10", "13:30"):
        real.fact("deadline_local", t)
        assert not real.view()["case"]["deadline_confirmed"]
        real.fact("deadline_confirmed", "true")
    r = real.send("get_options", mode="compare", choice="NONE")
    opt = next(o for o in r["offer"]["options"] if o["choice"] == "KEEP_FULL")
    assert opt["eta_local"] == "13:16"
    receipt = real.send(
        "confirm_choice",
        choice="KEEP_FULL",
        intent="explicit_choice",
        offer_id=r["offer"]["offer_id"],
    )["receipt"]
    assert receipt["retained_paise"] == 48000 and not real.count("refunds")


def test_cancel_only(real):
    r = real.send("get_options", mode="cancel_only", choice="NONE")
    assert [(x["choice"], x["refund_paise"]) for x in r["offer"]["options"]] == [
        ("CANCEL_ALL", 48000)
    ]
    assert not real.count("resolutions")


def test_pickup_conflict(real):
    q = real.guide()
    real.fact("pickup", "COLLECTED", "restaurant")
    real.send(
        "confirm_choice", choice="OMIT_STARTER", intent="explicit_choice", offer_id=q
    )
    assert not real.count("refunds")
    real.fact("pickup", "NOT_COLLECTED", "rider")
    real.fact("pickup", "COLLECTED", "restaurant")
    assert real.count("reviews") and not real.count("resolutions")


def test_missing_travel(real):
    real.fact("safely_stopped", "true", "rider")
    real.fact("at_restaurant", "true", "rider")
    assert not any(o["eta_local"] for o in real.view()["case"]["options"])


@pytest.mark.parametrize("delayed", [True, False])
def test_no_answer(real, delayed):
    real.demo("inject", delayed=delayed)
    real.fact("reachable", "false", "restaurant")
    real.send("get_options", mode="cancel_only", choice="NONE")
    view = real.view()["case"]
    assert not any(o["eta_local"] for o in view["options"])
    assert (
        any(o["eligible"] and o["choice"] == "CANCEL_ALL" for o in view["options"])
        == delayed
    )
    if not delayed:
        assert real.count("reviews")


@pytest.mark.parametrize("reason", ["ALLERGY", "USER_REQUEST"])
def test_review(real, reason):
    real.send("request_human", reason=reason)
    assert (
        real.count("reviews") == 1 and real.view()["case"]["review"]["reason"] == reason
    )


def test_resume_and_late_update(real):
    q = real.guide()
    real.login()
    real.send(
        "confirm_choice", offer_id=q, choice="OMIT_STARTER", intent="explicit_choice"
    )
    assert not real.count("refunds")
    real.fact("context", "read")
    offer = real.send("get_options", mode="compare", choice="NONE")["offer"]
    r = real.send(
        "confirm_choice",
        offer_id=offer["offer_id"],
        choice="OMIT_STARTER",
        intent="explicit_choice",
    )
    assert r["receipt"]
    real.fact("pickup", "COLLECTED", "restaurant")
    assert real.view()["case"]["receipt"] == r["receipt"] and real.count("refunds") == 1
    assert real.count("reviews")
