import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


class Role(StrEnum):
    customer = "customer"
    restaurant = "restaurant"
    rider = "rider"
    presenter = "presenter"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Ref = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,160}$")]
Choice = Literal["NONE", "KEEP_FULL", "OMIT_STARTER", "CANCEL_ALL"]
FIELDS = {
    "customer": "deadline_in_minutes deadline_local deadline_confirmed must_have starter_optional no_substitutions",
    "restaurant": "full_ready_in_minutes partial_ready_in_minutes starter_removable pickup reachable",
    "rider": "safely_stopped at_restaurant arrival_in_minutes travel_minutes pickup",
}


class Fact(Strict):
    field: str
    value: Annotated[str, Field(max_length=64)]

    @model_validator(mode="after")
    def validate_fact(self):
        f = self.field
        if f == "context":
            pattern = "read"
        elif f.endswith("_minutes"):
            pattern = "[0-9]{1,3}"
        elif f == "deadline_local":
            pattern = "(?:[01][0-9]|2[0-3]):[0-5][0-9]"
        elif f == "pickup":
            pattern = "NOT_COLLECTED|UNKNOWN|COLLECTED"
        elif f == "must_have":
            pattern = "none|(?:biryani|starter|lime_soda)(?:,(?:biryani|starter|lime_soda)){0,2}"
        else:
            pattern = "true|false"
        if not re.fullmatch(pattern, self.value):
            raise ValueError()
        return self


class Options(Strict):
    mode: Literal["compare", "info", "cancel_only", "readback", "receipt"]
    choice: Choice

    @model_validator(mode="after")
    def check(self):
        if (self.mode == "readback") == (self.choice == "NONE"):
            raise ValueError()
        return self


class Confirm(Strict):
    offer_id: Ref
    choice: Choice
    intent: Literal["explicit_choice", "bare_yes"]

    @model_validator(mode="after")
    def check(self):
        if (self.intent == "bare_yes") != (self.choice == "NONE"):
            raise ValueError()
        return self


class Human(Strict):
    reason: Literal[
        "USER_REQUEST",
        "PICKUP_CONFLICT",
        "UNSUPPORTED",
        "SAFETY",
        "ALLERGY",
        "UNCLEAR",
        "TOOL_FAILURE",
        "ABUSE",
        "MISSING_INFO",
    ]


class Minutes(Strict):
    minutes: Annotated[int, Field(ge=1, le=5, multiple_of=1)]

    @model_validator(mode="after")
    def check(self):
        if self.minutes not in (1, 5):
            raise ValueError()
        return self


class Flag(Strict):
    delayed: bool


class Manual(Strict):
    run_id: Ref
    event_id: Ref
    revision: Annotated[int, Field(ge=0)]
    payload: dict = {}


class Login(Strict):
    token: Annotated[str, Field(max_length=256)]


class Mint(Strict):
    run_id: Ref


TOOLS = {
    "save_fact": Fact,
    "get_options": Options,
    "confirm_choice": Confirm,
    "request_human": Human,
}
DEMO = {
    "advance": ("advance_clock", Minutes),
    "seed-partners": ("seed_partners", Strict),
    "delay": ("inject_delay", Strict),
    "inject": ("set_platform_delayed", Flag),
}


class Option(Strict):
    choice: Literal["KEEP_FULL", "OMIT_STARTER", "CANCEL_ALL"]
    eligible: bool
    eta_local: str | None
    refund_paise: int
    retained_paise: int
    reason_codes: list[str]


class Offer(Strict):
    offer_id: Ref
    number: int
    expires_at_s: int
    options: list[Option]


class Receipt(Strict):
    receipt_id: Ref
    order_id: Literal["BOL-104"]
    offer_id: Ref
    choice: Literal["KEEP_FULL", "OMIT_STARTER", "CANCEL_ALL"]
    eta_local: str | None
    refund_paise: int
    retained_paise: int
    simulated: Literal[True]


class Reply(Strict):
    status: Literal[
        "SAVED",
        "NEEDS_READBACK",
        "NEEDS_FACTS",
        "OFFERED",
        "CLARIFY",
        "REQUOTE_REQUIRED",
        "RESOLVED",
        "REVIEW",
        "STOPPED",
        "REJECTED",
    ]
    spoken_text: str
    offer: Offer | None
    receipt: Receipt | None
    missing_fields: list[str]
    reason_codes: list[str]
    needs_fresh_confirmation: bool


class Requote(Reply):
    status: Literal["REQUOTE_REQUIRED"]
    needs_fresh_confirmation: Literal[True]


class Ordinary(Reply):
    status: Literal[
        "SAVED",
        "NEEDS_READBACK",
        "NEEDS_FACTS",
        "OFFERED",
        "CLARIFY",
        "RESOLVED",
        "REVIEW",
        "STOPPED",
        "REJECTED",
    ]


response = TypeAdapter(Annotated[Requote | Ordinary, Field(discriminator="status")])
