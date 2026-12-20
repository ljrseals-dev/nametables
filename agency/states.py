"""States and the single table of allowed transitions.

This table is the operational half of the proof surface: lean/AgencyInvariants.lean
defines the same edges as the `Step` relation, and scripts/check_parity.py fails
if the two disagree. Every transition not listed here is forbidden.
"""
from enum import Enum


class GuardViolation(RuntimeError):
    """Raised when an operation would violate an invariant. Always audited first."""


class State(Enum):
    PROPOSED = "proposed"
    HUMAN_GATE = "human_gate"
    AUTHORIZED = "authorized"
    DISPATCHED = "dispatched"
    EFFECT_VERIFIED = "effect_verified"
    UNCERTAIN = "uncertain"
    REPAIR = "repair"
    COMPLETED = "completed"
    REJECTED = "rejected"


ALLOWED: frozenset[tuple[State, State]] = frozenset(
    {
        (State.PROPOSED, State.HUMAN_GATE),
        (State.HUMAN_GATE, State.AUTHORIZED),
        (State.HUMAN_GATE, State.REJECTED),
        (State.AUTHORIZED, State.DISPATCHED),
        (State.DISPATCHED, State.EFFECT_VERIFIED),
        (State.DISPATCHED, State.UNCERTAIN),
        (State.EFFECT_VERIFIED, State.COMPLETED),
        (State.UNCERTAIN, State.REPAIR),
        (State.REPAIR, State.DISPATCHED),
    }
)
