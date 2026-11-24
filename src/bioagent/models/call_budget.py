"""Optional parent-turn budget, explicitly propagated across detached work."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

if TYPE_CHECKING:
    from bioagent.workbench.harness.store import HarnessStore


@dataclass(frozen=True)
class CallBudget:
    ledger: "HarnessStore"
    turn_id: UUID
    allow_waiting: bool = False


_budget: ContextVar[CallBudget | None] = ContextVar("parent_turn_budget", default=None)
_purpose: ContextVar[str] = ContextVar("model_purpose", default="chat")
_reservation: ContextVar[str | None] = ContextVar("model_reservation", default=None)
_usage_ref: ContextVar[str | None] = ContextVar("budget_usage_ref", default=None)


@contextmanager
def budget_scope(binding: CallBudget | None) -> Iterator[None]:
    token = _budget.set(binding)
    try:
        yield
    finally:
        _budget.reset(token)


@contextmanager
def purpose_scope(purpose: str) -> Iterator[None]:
    token = _purpose.set(purpose)
    try:
        yield
    finally:
        _purpose.reset(token)


@contextmanager
def reserved_request(identity: str | None) -> Iterator[None]:
    token = _reservation.set(identity)
    try:
        yield
    finally:
        _reservation.reset(token)


@contextmanager
def usage_reference(identity: str) -> Iterator[None]:
    token = _usage_ref.set(identity)
    try:
        yield
    finally:
        _usage_ref.reset(token)


@contextmanager
def model_request(purpose: str) -> Iterator[None]:
    binding = _budget.get()
    identity = (
        binding.ledger.reserve_request(binding.turn_id, {}, purpose=purpose,
            allow_waiting=binding.allow_waiting) if binding else None
    )
    try:
        with reserved_request(identity):
            yield
    except BaseException:
        if binding and identity:
            binding.ledger.finish_request(identity, "FAILED", _usage_ref.get())
        raise
    else:
        if binding and identity:
            binding.ledger.finish_request(identity, "SUCCEEDED", _usage_ref.get())


class BudgetCallback(BaseCallbackHandler):
    raise_error = True
    run_inline = True

    def __init__(self) -> None:
        self.pending: dict[UUID, tuple[CallBudget, str]] = {}

    def on_chat_model_start(
        self, serialized: dict[str, Any], messages: Any, *, run_id: UUID, **kwargs: Any
    ) -> None:
        binding = _budget.get()
        if binding is not None:
            identity = _reservation.get()
            if identity is None or not binding.ledger.claim_request(identity, str(run_id)):
                identity = binding.ledger.reserve_request(
                    binding.turn_id, {}, purpose=_purpose.get(), allow_waiting=binding.allow_waiting
                )
                binding.ledger.claim_request(identity, str(run_id))
            self.pending[run_id] = (binding, identity)

    def _finish(self, run_id: UUID, status: str) -> None:
        saved = self.pending.pop(run_id, None)
        if saved:
            saved[0].ledger.finish_request(saved[1], status, str(run_id))

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        self._finish(run_id, "SUCCEEDED")

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self._finish(run_id, "FAILED")


def request_options() -> dict[str, Any]:
    binding = _budget.get()
    return (
        {"timeout": min(60.0, binding.ledger.remaining_seconds(binding.turn_id))} if binding else {}
    )
