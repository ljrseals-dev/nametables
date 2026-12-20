import pytest

from agency.adjudicate import (Citation, CitationStatus, Divergence, Evidence,
                               MalformedGate, Outcome, adjudicate)
from agency.guards import Budget, require_trust, sha256_text, statement_lock
from agency.review import ReviewQueue
from agency.states import GuardViolation

HUMANS = {"Ana Ruiz", "Raj Patel"}
H = "a" * 64


def res(kind="other", n=1, **kw):
    return [Citation(f"s{n}", "p1", CitationStatus.RESOLVED, kind, H, **kw)]


STRONG = Evidence(tuple(res("authoritative", 1) + res("other", 2) + res("other", 3)))
WEAK = Evidence(tuple(res("other", 1)))


def go(div, proposed, evidence=STRONG, **kw):
    kw.setdefault("owner", "Ana Ruiz")
    kw.setdefault("humans", HUMANS)
    return adjudicate(div, proposed, evidence, **kw)


# -- score and levels -----------------------------------------------------
@pytest.mark.parametrize("total,level", [
    (0, 0), (2, 0), (3, 1), (4, 1), (5, 2), (6, 2), (7, 3), (9, 3), (10, 4), (12, 4)])
def test_level_bands(total, level):
    parts = [min(3, max(0, total - 3 * i)) for i in range(4)]
    d = Divergence(*parts)
    assert d.total == total and d.level == level


@pytest.mark.parametrize("bad", [-1, 4, 2.5, "1"])
def test_components_are_validated(bad):
    with pytest.raises(ValueError):
        Divergence(bad, 0, 0, 0)


# -- evidence floor -------------------------------------------------------
def test_resolved_citation_needs_a_content_hash():
    with pytest.raises(ValueError):
        Citation("doc", "p1", CitationStatus.RESOLVED, "authoritative")


def test_floor_needs_three_resolved_and_one_authoritative():
    assert STRONG.floor_met()
    assert not WEAK.floor_met()
    no_auth = Evidence(tuple(res("other", 1) + res("other", 2) + res("other", 3)))
    assert not no_auth.floor_met()


def test_load_bearing_unresolved_citation_breaks_the_floor():
    shaky = Citation("x", "p", CitationStatus.UNRESOLVED, "other", load_bearing=True)
    assert not Evidence(STRONG.citations + (shaky,)).floor_met()


def test_level4_without_floor_is_capped_at_3():
    d = go(Divergence(3, 3, 3, 3), Outcome.CONDITIONAL, WEAK,
           condition="Re-score after two more sources resolve")
    assert d.computed_level == 4 and d.level == 3
    assert any("capped" in n for n in d.notes)


def test_level4_with_floor_only_allows_deny_or_escalate():
    with pytest.raises(MalformedGate):
        go(Divergence(3, 3, 3, 3), Outcome.CONDITIONAL, condition="x")
    d = go(Divergence(3, 3, 3, 3), Outcome.DENY, condition="c", protects="I1")
    assert d.level == 4 and d.priority == "P1" and d.review_required


# -- gate rules -----------------------------------------------------------
def test_allow_at_level_0_and_1():
    assert go(Divergence(0, 0, 1, 0), Outcome.ALLOW).outcome is Outcome.ALLOW
    assert go(Divergence(1, 1, 1, 1), Outcome.ALLOW).outcome is Outcome.ALLOW


def test_allow_downgrades_at_level_2():
    d = go(Divergence(2, 2, 1, 0), Outcome.ALLOW, condition="Owner signs addendum")
    assert d.outcome is Outcome.CONDITIONAL


def test_level_2_plus_needs_a_condition():
    with pytest.raises(MalformedGate):
        go(Divergence(2, 2, 1, 0), Outcome.CONDITIONAL)


def test_deny_needs_protects_and_escalate_needs_recipient():
    d = Divergence(2, 2, 2, 1)
    with pytest.raises(MalformedGate):
        go(d, Outcome.DENY, condition="c")
    with pytest.raises(MalformedGate):
        go(d, Outcome.ESCALATE, condition="c")
    with pytest.raises(MalformedGate):
        go(d, Outcome.ESCALATE, condition="c", recipient="the team")
    ok = go(d, Outcome.ESCALATE, condition="c", recipient="Raj Patel")
    assert ok.review_required


def test_missing_owner_forces_escalate_at_any_level():
    for owner in ("team", "model", "Unknown Person"):
        d = go(Divergence(0, 0, 0, 0), Outcome.ALLOW, owner=owner)
        assert d.outcome is Outcome.ESCALATE and not d.owner_ok and d.review_required


def test_claim_may_lower_but_never_raise_a_level():
    raised = go(Divergence(0, 0, 1, 0), Outcome.ALLOW, claimed_level=4)
    assert raised.level == 0
    lowered = go(Divergence(2, 2, 2, 1), Outcome.CONDITIONAL,
                 claimed_level=1, condition="c")
    assert lowered.level == 1


def test_level_3_goes_to_review():
    d = go(Divergence(2, 2, 1, 0), Outcome.CONDITIONAL, condition="c")
    assert d.level == 2 and not d.review_required
    d3 = go(Divergence(2, 2, 2, 1), Outcome.CONDITIONAL, condition="c")
    assert d3.level == 3 and d3.review_required


# -- guards ---------------------------------------------------------------
def test_budget_blocks_before_mutation():
    b = Budget(limit=100, spent=60)
    with pytest.raises(GuardViolation):
        b.spend(50)
    assert b.spent == 60
    b.spend(40)
    assert b.spent == 100
    b.circuit_open = True
    with pytest.raises(GuardViolation):
        b.spend(0)
    assert b.spent == 100


def test_trust_threshold():
    require_trust(0.8, 0.75)
    with pytest.raises(GuardViolation):
        require_trust(0.7, 0.75)


def test_statement_lock():
    locked = sha256_text("Only verified work completes.")
    statement_lock(locked, "Only verified work completes.")
    with pytest.raises(GuardViolation):
        statement_lock(locked, "Mostly verified work completes.")


# -- review queue ---------------------------------------------------------
def test_only_registered_humans_decide_and_only_once():
    d = go(Divergence(3, 3, 3, 3), Outcome.DENY, condition="c", protects="I1")
    q = ReviewQueue(HUMANS)
    q.queue("f-1", "high severity", d)
    assert len(q.pending()) == 1
    with pytest.raises(GuardViolation):
        q.decide("f-1", "model", "approve")
    q.decide("f-1", "Raj Patel", "reject")
    assert q.pending() == []
    with pytest.raises(GuardViolation):
        q.decide("f-1", "Ana Ruiz", "approve")
    assert q.chain.verify()
