"""Divergence scoring, evidence floor and gate adjudication (I11).

Scores are inputs. This module checks arithmetic and rules; it does not decide
whether a score is honest. `scored_by` is recorded so a human reviewer can tell
a self-score from an independent one, and Level 3+ always goes to review.
"""
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Optional

LEVEL_BANDS = ((0, 2), (3, 4), (5, 6), (7, 9), (10, 12))
PRIORITY = {0: "P5", 1: "P4", 2: "P3", 3: "P2", 4: "P1"}
AUTHORITATIVE_KINDS = frozenset({"authoritative", "case_study", "anti_pattern"})
_HEX64 = re.compile(r"[0-9a-f]{64}")


class MalformedGate(ValueError):
    """The gate as proposed breaks a rule of the master prompt."""


class Outcome(str, Enum):
    ALLOW = "ALLOW"
    CONDITIONAL = "CONDITIONAL"
    DENY = "DENY"
    ESCALATE = "ESCALATE"


# ESCALATE is always available. ALLOW needs Level < 2; Level 4 never allows.
PERMITTED = {
    0: {Outcome.ALLOW, Outcome.CONDITIONAL, Outcome.ESCALATE},
    1: {Outcome.ALLOW, Outcome.CONDITIONAL, Outcome.ESCALATE},
    2: {Outcome.CONDITIONAL, Outcome.DENY, Outcome.ESCALATE},
    3: {Outcome.CONDITIONAL, Outcome.DENY, Outcome.ESCALATE},
    4: {Outcome.DENY, Outcome.ESCALATE},
}


class CitationStatus(Enum):
    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class Citation:
    source: str
    locator: str
    status: CitationStatus
    kind: str = "other"
    content_sha256: Optional[str] = None  # hash of the text actually read
    load_bearing: bool = False

    def __post_init__(self) -> None:
        if self.status is CitationStatus.RESOLVED and not _HEX64.fullmatch(
            self.content_sha256 or ""
        ):
            raise ValueError(
                "a RESOLVED citation needs the sha256 of the content that was read"
            )


@dataclass(frozen=True)
class Evidence:
    citations: tuple[Citation, ...] = ()

    def floor_met(self) -> bool:
        resolved = [c for c in self.citations if c.status is CitationStatus.RESOLVED]
        if len(resolved) < 3:
            return False
        if not any(c.kind in AUTHORITATIVE_KINDS for c in resolved):
            return False
        return not any(
            c.load_bearing and c.status is not CitationStatus.RESOLVED
            for c in self.citations
        )


@dataclass(frozen=True)
class Divergence:
    p: int
    s: int
    w: int
    a: int
    scored_by: str = "unspecified"

    def __post_init__(self) -> None:
        for name in ("p", "s", "w", "a"):
            v = getattr(self, name)
            if not isinstance(v, int) or not 0 <= v <= 3:
                raise ValueError(f"{name} must be an integer 0-3, got {v!r}")

    @property
    def total(self) -> int:
        return self.p + self.s + self.w + self.a

    @property
    def level(self) -> int:
        for lvl, (lo, hi) in enumerate(LEVEL_BANDS):
            if lo <= self.total <= hi:
                return lvl
        raise AssertionError("unreachable: total is 0-12")


@dataclass(frozen=True)
class Decision:
    outcome: Outcome
    computed_level: int
    level: int
    priority: str
    review_required: bool
    condition: Optional[str]
    owner_ok: bool
    notes: tuple[str, ...] = field(default_factory=tuple)


def adjudicate(
    div: Divergence,
    proposed: Outcome,
    evidence: Evidence,
    *,
    owner: str,
    humans: Iterable[str],
    claimed_level: Optional[int] = None,
    condition: Optional[str] = None,
    protects: Optional[str] = None,
    recipient: Optional[str] = None,
) -> Decision:
    notes: list[str] = []
    registry = frozenset(humans)
    owner_ok = owner in registry and owner.strip().lower() not in {
        "", "team", "model", "agent", "maintainers", "owner"
    }

    computed = div.level
    level = computed
    if claimed_level is not None:
        if claimed_level > computed:
            notes.append("claimed level above computed level was clamped down")
        else:
            level = claimed_level

    if level == 4 and not evidence.floor_met():
        level = 3
        notes.append("evidence floor not met: capped at Level 3")

    if not owner_ok:
        notes.append("no named owner in the registry: forced to ESCALATE")
        return Decision(Outcome.ESCALATE, computed, level, PRIORITY[level],
                        True, condition, False, tuple(notes))

    outcome = proposed
    if outcome is Outcome.ALLOW and level >= 2:
        outcome = Outcome.CONDITIONAL
        notes.append("ALLOW downgraded to CONDITIONAL at Level 2+")
    if outcome not in PERMITTED[level]:
        raise MalformedGate(f"{outcome.value} is not permitted at Level {level}")

    if level >= 2 and not condition:
        raise MalformedGate("Level 2+ gates need the falsifiable condition")
    if outcome is Outcome.CONDITIONAL and not condition:
        raise MalformedGate("CONDITIONAL needs the condition and who can clear it")
    if outcome is Outcome.DENY and not protects:
        raise MalformedGate("DENY must name the invariant it protects")
    if outcome is Outcome.ESCALATE and not recipient:
        raise MalformedGate("ESCALATE must name the human who receives it")
    if recipient is not None and recipient not in registry:
        raise MalformedGate("ESCALATE recipient must be a named human in the registry")

    review = level >= 3 or outcome in (Outcome.DENY, Outcome.ESCALATE)
    return Decision(outcome, computed, level, PRIORITY[level], review,
                    condition, True, tuple(notes))
