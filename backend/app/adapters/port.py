from typing import Protocol


class EnginePort(Protocol):
    def initial_state(self, run_id: str, *, now_s: int) -> dict: ...
    def apply_command(self, state: dict, command: dict, *, now_s: int) -> dict: ...
    def project_case(self, state: dict, *, now_s: int) -> dict: ...


def load(mode: str) -> EnginePort:
    if mode == "fixture":
        from . import fixture

        return fixture
    if mode != "real":
        raise RuntimeError("Unknown ENGINE_MODE")
    try:
        from backend.app.domain import engine
    except ImportError as exc:
        raise RuntimeError(
            "Install BOL/1.0 backend/app/domain/engine.py or explicitly select ENGINE_MODE=fixture for local development."
        ) from exc
    return engine
