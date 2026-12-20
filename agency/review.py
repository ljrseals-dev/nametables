"""Watchtower pattern: detection and review, never enforcement.

Only a person in the registry can record a decision. The registry is the only
thing this code can check: it cannot tell a human from a script using a human's
name. Protect who can call `decide` at the process boundary.
"""
from dataclasses import dataclass
from typing import Iterable, Optional

from .adjudicate import Decision
from .audit import AuditChain
from .states import GuardViolation

CHOICES = frozenset({"approve", "reject", "escalate"})


@dataclass
class Finding:
    finding_id: str
    summary: str
    decision: Decision
    human_decision: Optional[str] = None
    decided_by: Optional[str] = None


class ReviewQueue:
    def __init__(self, humans: Iterable[str], chain: Optional[AuditChain] = None):
        self.humans = frozenset(humans)
        self.chain = chain if chain is not None else AuditChain()
        self._items: dict[str, Finding] = {}

    def queue(self, finding_id: str, summary: str, decision: Decision) -> Finding:
        if finding_id in self._items:
            raise GuardViolation(f"duplicate finding id: {finding_id}")
        item = Finding(finding_id, summary, decision)
        self._items[finding_id] = item
        self.chain.append("queued", {"finding_id": finding_id,
                                      "outcome": decision.outcome.value,
                                      "level": decision.level})
        return item

    def pending(self) -> list[Finding]:
        return [f for f in self._items.values() if f.human_decision is None]

    def decide(self, finding_id: str, human: str, choice: str) -> Finding:
        if human not in self.humans:
            raise GuardViolation("only a named human in the registry may decide")
        if choice not in CHOICES:
            raise ValueError(f"choice must be one of {sorted(CHOICES)}")
        item = self._items[finding_id]
        if item.human_decision is not None:
            raise GuardViolation("finding already decided")
        item.human_decision, item.decided_by = choice, human
        self.chain.append("decided", {"finding_id": finding_id,
                                       "human": human, "choice": choice})
        return item
