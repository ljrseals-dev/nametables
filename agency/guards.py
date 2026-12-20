"""Standalone guards: budget (I7), trust threshold (I8), statement lock (I10)."""
import hashlib
from dataclasses import dataclass

from .states import GuardViolation


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class Budget:
    """I7: a spend is checked first and applied only if every check passes."""
    limit: float
    spent: float = 0.0
    circuit_open: bool = False

    def spend(self, amount: float) -> None:
        if self.circuit_open:
            raise GuardViolation("budget_safety: circuit open, spend blocked")
        if amount < 0:
            raise GuardViolation("budget_safety: negative spend")
        if self.spent + amount > self.limit:
            raise GuardViolation("budget_safety: spend would exceed the limit")
        self.spent += amount  # mutation happens last


def require_trust(trust_score: float, required_threshold: float) -> None:
    """I8: higher-risk actions carry a higher required threshold."""
    if trust_score < required_threshold:
        raise GuardViolation(
            "risk_calibrated_admissibility: trust below required threshold"
        )


def statement_lock(approved_sha256: str, current_text: str) -> None:
    """I10: an approved statement cannot silently change."""
    if sha256_text(current_text) != approved_sha256:
        raise GuardViolation("statement_lock_integrity: approved statement changed")
