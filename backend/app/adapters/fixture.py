"""Finite screen recordings. Only the two guided scripts have settlement frames."""

from copy import deepcopy
from uuid import uuid4

TRACE = [
    ("deadline_in_minutes", "15"),
    ("deadline_confirmed", "true"),
    ("must_have", "biryani"),
    ("starter_optional", "true"),
    ("no_substitutions", "true"),
]
PARTNERS = {
    "restaurant": dict(
        full_ready_in_minutes="20",
        partial_ready_in_minutes="0",
        starter_removable="true",
        pickup="NOT_COLLECTED",
        reachable="true",
    ),
    "rider": dict(
        safely_stopped="true",
        at_restaurant="true",
        travel_minutes="8",
        pickup="NOT_COLLECTED",
    ),
}


def frame(choice, eligible, eta, refund, retained):
    return dict(
        choice=choice,
        eligible=eligible,
        eta_local=eta,
        refund_paise=refund,
        retained_paise=retained,
        reason_codes=[] if eligible else ["AFTER_DEADLINE"],
    )


FULL = frame("KEEP_FULL", False, "13:16", 0, 48000)
OMIT = frame("OMIT_STARTER", True, "12:56", 18000, 30000)
LATE = frame("OMIT_STARTER", False, "13:07", 18000, 30000)
CANCEL = frame("CANCEL_ALL", True, None, 48000, 0)


def initial_state(run_id, *, now_s):
    return dict(
        step=0,
        owner=None,
        view=dict(
            run_id=run_id,
            order_id="BOL-104",
            phase="GATHERING",
            story_time="12:45",
            deadline_local=None,
            deadline_confirmed=False,
            paid_paise=48000,
            items=[
                dict(id=i, label=label, paid_paise=p)
                for i, label, p in [
                    ("biryani", "Biryani", 25000),
                    ("starter", "Starter", 18000),
                    ("lime_soda", "Lime soda", 5000),
                ]
            ],
            roles=dict(customer=[], restaurant=[], rider=[]),
            options=[],
            current_offer=None,
            last_offer=None,
            last_offer_reason=None,
            receipt=None,
            review=None,
        ),
    )


def project_case(state, *, now_s):
    v = deepcopy(state["view"])
    if v["current_offer"] and now_s >= v["current_offer"]["expires_at_s"]:
        v.update(
            last_offer=v["current_offer"],
            last_offer_reason="EXPIRED",
            current_offer=None,
            phase="GATHERING",
        )
    return v


def apply_command(state, command, *, now_s):
    s = deepcopy(state)
    v = s["view"] = project_case(s, now_s=now_s)
    a, p, role, src, sid = [
        command[k] for k in ("action", "payload", "role", "source", "session_id")
    ]
    r = dict(
        status="SAVED",
        spoken_text="Recorded in development fixture.",
        offer=None,
        receipt=None,
        missing_fields=[],
        reason_codes=[],
        needs_fresh_confirmation=False,
    )
    out = dict(state=s, reply=r, events=[], resolution=None, review=None)

    def fact(who, f, x):
        v["roles"][who] = [y for y in v["roles"][who] if y["field"] != f] + [
            dict(field=f, value=x, story_time=v["story_time"], source=src, stale=False)
        ]

    def offer(n, options):
        s["owner"] = sid
        r["offer"] = v["current_offer"] = dict(
            offer_id="of-" + uuid4().hex,
            number=n,
            expires_at_s=now_s + 120,
            options=options,
        )
        v["phase"] = "AWAITING_CONFIRMATION"

    def reject():
        r.update(
            status="REJECTED",
            spoken_text="Outside the two guided traces. Reset to rehearse again.",
        )
        return out

    q = v["current_offer"]
    k = s["step"]
    if a == "request_human":
        v.update(phase="REVIEW" if not v["receipt"] else "RESOLVED", current_offer=None)
        out["review"] = v["review"] = dict(
            reason=p["reason"],
            summary="Operator review requested",
            open_question="Check order with caller",
        )
        r.update(status="REVIEW", spoken_text="Review recorded.")
    elif v["receipt"]:
        r.update(
            status="RESOLVED",
            spoken_text="Order closed. Check the updated ticket.",
            receipt=v["receipt"] if role == "customer" else None,
        )
        return out
    elif a == "save_fact" and p["field"] == "context":
        r["spoken_text"] = "Demo time " + v["story_time"]
        return out
    elif v["review"]:
        return reject()
    elif a == "save_fact":
        f, x = p["field"], p["value"]
        fact(role, f, x)
        if role == "customer" and 0 <= k < 5 and (f, x) == TRACE[k]:
            s["step"] += 1
            if k == 0:
                v["deadline_local"] = "13:00"
                r.update(
                    status="NEEDS_READBACK", spoken_text="So, by 1 PM. Is that right?"
                )
            if k == 1:
                v["deadline_confirmed"] = True
        else:
            s["step"] = -1
            v.update(current_offer=None, options=[], phase="GATHERING")
            r["spoken_text"] = "Manual observation only. Reset for a guided fixture."
    elif a == "seed_partners" and v["story_time"] == "12:45":
        v["story_time"] = "12:46"
        for who, fields in PARTNERS.items():
            for f, x in fields.items():
                fact(who, f, x)
        if k == 5:
            s["step"] = 6
            v["options"] = [FULL, OMIT, CANCEL]
    elif a == "advance_clock":
        h, m = map(int, v["story_time"].split(":"))
        h, m = divmod(h * 60 + m + p["minutes"], 60)
        v.update(
            story_time=f"{h % 24:02}:{m:02}",
            current_offer=None,
            options=[],
            phase="GATHERING",
        )
        s["step"] = -1
    elif a == "get_options" and p["mode"] == "compare" and k == 6:
        offer(1, [OMIT, CANCEL])
        s["step"] = 7
        r.update(
            status="OFFERED",
            spoken_text="Offer 1 · Without starter by 12:56 PM, ₹180 back. Or cancel everything for ₹480.",
        )
    elif a == "inject_delay" and k == 7 and q:
        v.update(
            story_time="12:47",
            current_offer=None,
            last_offer=q,
            last_offer_reason="PACKING_DELAY",
            options=[FULL, LATE, CANCEL],
            phase="CHECKING",
        )
        fact("restaurant", "partial_ready_in_minutes", "10")
        s["step"] = 8
        r["spoken_text"] = "Packing delayed by 10 minutes."
    elif a == "confirm_choice" and sid == s["owner"]:
        if (
            k == 8
            and p["offer_id"] == v["last_offer"]["offer_id"]
            and p["choice"] == "OMIT_STARTER"
        ):
            offer(2, [CANCEL])
            s["step"] = 9
            r.update(
                status="REQUOTE_REQUIRED",
                needs_fresh_confirmation=True,
                reason_codes=["PACKING_DELAY"],
                spoken_text="Old approval rejected. Arrival is now 1:07 PM. Offer 2 · Cancel everything for ₹480?",
            )
        elif (
            q
            and p["offer_id"] == q["offer_id"]
            and (k, p["choice"]) in [(7, "OMIT_STARTER"), (9, "CANCEL_ALL")]
        ):
            sample = OMIT if k == 7 else CANCEL
            receipt = dict(
                receipt_id="rc-" + uuid4().hex,
                order_id="BOL-104",
                offer_id=q["offer_id"],
                simulated=True,
                **{
                    i: sample[i]
                    for i in ["choice", "refund_paise", "retained_paise", "eta_local"]
                },
            )
            out["resolution"] = receipt
            v.update(phase="RESOLVED", receipt=receipt, current_offer=None)
            r.update(
                status="RESOLVED",
                receipt=receipt,
                spoken_text="Simulated receipt issued.",
            )
        else:
            return reject()
    else:
        return reject()
    out["events"].append(
        dict(
            kind=r["status"],
            summary=r["spoken_text"]
            if a != "save_fact"
            else p["field"].replace("_", " ") + " recorded",
            story_time=v["story_time"],
            role=role,
            source=src,
        )
    )
    return out
