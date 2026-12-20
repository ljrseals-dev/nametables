"""Responsibility state machine.

Every transition goes through `_move`, which checks the single ALLOWED table.
Guard failures are written to the audit chain *before* the exception is raised,
so a refused action leaves evidence.

Invariants enforced here (the edge-level ones are also proved in Lean):
  I1  HUMAN_GATE never dispatches directly
  I2  PROPOSED never becomes AUTHORIZED; only HUMAN_GATE -> AUTHORIZED, by a named human
  I3  a transport/API receipt is not effect verification
  I4  UNCERTAIN never becomes COMPLETED
  I5  only EFFECT_VERIFIED enters COMPLETED
  I6  REPAIR -> DISPATCHED needs a fresh, single-use authorization
"""
from dataclasses import dataclass
from typing import Iterable, Optional

from .audit import AuditChain
from .states import ALLOWED, GuardViolation, State

PLACEHOLDER_NAMES = frozenset(
    {"", "team", "model", "agent", "maintainers", "owner",
     "named-human-owner", "replace-with-named-human"}
)
# Evidence kinds that can show an external effect happened. A bare "receipt"
# (transport or API acknowledgement) is deliberately absent.
EFFECT_KINDS = frozenset({"independent_check", "state_readback", "human_attestation"})


@dataclass(frozen=True)
class Authorization:
    approver: str
    nonce: int


@dataclass(frozen=True)
class EffectEvidence:
    verifier: str
    kind: str
    reference: str


class Machine:
    def __init__(self, owner: str, humans: Iterable[str],
                 chain: Optional[AuditChain] = None):
        self.humans = frozenset(humans)
        self.chain = chain if chain is not None else AuditChain()
        self._state = State.PROPOSED
        self._auth: Optional[Authorization] = None
        self._nonce = 0
        self._dispatcher: Optional[str] = None
        if not self._is_named_human(owner):
            raise GuardViolation(
                f"owner must be a named human in the registry, got {owner!r}"
            )
        self.owner = owner

    @property
    def state(self) -> State:
        return self._state

    # -- internals ---------------------------------------------------------
    def _is_named_human(self, name: object) -> bool:
        return (
            isinstance(name, str)
            and name.strip().lower() not in PLACEHOLDER_NAMES
            and name in self.humans
        )

    def _violate(self, code: str, message: str, **ctx: object) -> None:
        self.chain.append(
            "violation",
            {"code": code, "state": self._state.value, "message": message, **ctx},
        )
        raise GuardViolation(f"{code}: {message}")

    def _require_human(self, name: str, role: str) -> None:
        if not self._is_named_human(name):
            self._violate("not_a_named_human",
                          f"{role} must be a named human in the registry",
                          role=role, given=str(name))

    def _require_edge(self, nxt: State, actor: str) -> None:
        if (self._state, nxt) not in ALLOWED:
            self._violate(
                "edge_not_allowed",
                f"{self._state.value} -> {nxt.value} is not an allowed transition",
                actor=actor, target=nxt.value,
            )

    def _move(self, nxt: State, actor: str, reason: str, **meta: object) -> None:
        self._require_edge(nxt, actor)
        self.chain.append(
            "transition",
            {"prev": self._state.value, "nxt": nxt.value, "actor": actor,
             "reason": reason, **meta},
        )
        self._state = nxt

    def _issue_authorization(self, approver: str) -> None:
        self._nonce += 1
        self._auth = Authorization(approver, self._nonce)

    # -- public operations -------------------------------------------------
    def submit(self, actor: str, reason: str = "submitted for human review") -> None:
        if not actor or not actor.strip():
            self._violate("empty_actor", "submit requires an actor")
        self._move(State.HUMAN_GATE, actor, reason)

    def approve(self, approver: str, reason: str) -> None:
        self._require_human(approver, "approver")
        self._move(State.AUTHORIZED, approver, reason)
        self._issue_authorization(approver)
        self.chain.append("authorization",
                          {"approver": approver, "nonce": self._nonce})

    def reject(self, approver: str, reason: str) -> None:
        self._require_human(approver, "approver")
        self._move(State.REJECTED, approver, reason)

    def reauthorize(self, approver: str, reason: str) -> None:
        """Issue a fresh single-use authorization. Only valid while in REPAIR."""
        if self._state is not State.REPAIR:
            self._violate("reauthorize_only_in_repair",
                          "fresh authorization is only issued in REPAIR")
        self._require_human(approver, "approver")
        self._issue_authorization(approver)
        self.chain.append("authorization",
                          {"approver": approver, "nonce": self._nonce,
                           "reason": reason})

    def dispatch(self, dispatcher: str, reason: str = "dispatch") -> None:
        self._require_edge(State.DISPATCHED, dispatcher)
        if self._auth is None:
            self._violate("no_fresh_authorization",
                          "dispatch needs an unused authorization",
                          actor=dispatcher)
        auth, self._auth = self._auth, None  # single use
        self._dispatcher = dispatcher
        assert auth is not None
        self._move(State.DISPATCHED, dispatcher, reason,
                   approver=auth.approver, nonce=auth.nonce)

    def verify_effect(self, evidence: EffectEvidence) -> None:
        self._require_edge(State.EFFECT_VERIFIED, evidence.verifier)
        if evidence.kind not in EFFECT_KINDS:
            self._violate("receipt_is_not_effect",
                          f"evidence kind {evidence.kind!r} cannot verify an effect",
                          kind=evidence.kind)
        if not evidence.verifier or evidence.verifier == self._dispatcher:
            self._violate("verifier_not_independent",
                          "verifier must differ from the dispatcher",
                          verifier=evidence.verifier)
        self._move(State.EFFECT_VERIFIED, evidence.verifier,
                   "effect verified", kind=evidence.kind,
                   reference=evidence.reference)

    def flag_uncertain(self, observer: str, reason: str) -> None:
        self._move(State.UNCERTAIN, observer, reason)

    def begin_repair(self, actor: str, reason: str) -> None:
        self._require_human(actor, "repair lead")
        self._move(State.REPAIR, actor, reason)

    def complete(self, actor: str, reason: str = "verified completion") -> None:
        self._move(State.COMPLETED, actor, reason)
