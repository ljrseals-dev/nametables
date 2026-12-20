import pytest

from agency.machine import EffectEvidence, Machine
from agency.states import ALLOWED, GuardViolation, State

HUMANS = {"Ana Ruiz", "Raj Patel"}
GOOD = EffectEvidence("verifier-bot", "state_readback", "ticket-17")


def fresh() -> Machine:
    return Machine("Ana Ruiz", HUMANS)


def to_dispatched(m: Machine) -> None:
    m.submit("proposer-bot")
    m.approve("Raj Patel", "reviewed")
    m.dispatch("dispatcher-bot")


def last_violation(m: Machine) -> dict:
    entry = m.chain.entries[-1]
    assert entry["event"] == "violation"
    return entry["payload"]


# -- the transition table -------------------------------------------------
ALL_PAIRS = [(a, b) for a in State for b in State]


@pytest.mark.parametrize("a,b", [p for p in ALL_PAIRS if p not in ALLOWED])
def test_every_disallowed_edge_is_refused_and_audited(a, b):
    m = fresh()
    m._state = a
    with pytest.raises(GuardViolation):
        m._move(b, "tester", "should fail")
    assert m.state is a
    assert last_violation(m)["code"] == "edge_not_allowed"


@pytest.mark.parametrize("a,b", sorted(ALLOWED, key=lambda p: (p[0].value, p[1].value)))
def test_every_allowed_edge_moves(a, b):
    m = fresh()
    m._state = a
    m._move(b, "tester", "ok")
    assert m.state is b


# -- bypasses the earlier design allowed ----------------------------------
def test_proposal_cannot_dispatch():
    m = fresh()
    with pytest.raises(GuardViolation):
        m.dispatch("bot")
    assert m.state is State.PROPOSED


def test_cannot_verify_or_complete_from_proposed():
    m = fresh()
    with pytest.raises(GuardViolation):
        m.verify_effect(GOOD)
    with pytest.raises(GuardViolation):
        m.complete("Ana Ruiz")


def test_human_gate_cannot_dispatch():
    m = fresh()
    m.submit("proposer-bot")
    with pytest.raises(GuardViolation):
        m.dispatch("bot")


def test_uncertain_cannot_complete():
    m = fresh()
    to_dispatched(m)
    m.flag_uncertain("observer", "no confirmation")
    with pytest.raises(GuardViolation):
        m.complete("Ana Ruiz")


def test_authorized_without_token_cannot_dispatch():
    m = fresh()
    m._state = State.AUTHORIZED
    with pytest.raises(GuardViolation):
        m.dispatch("bot")
    assert last_violation(m)["code"] == "no_fresh_authorization"


# -- receipts and verification --------------------------------------------
def test_receipt_is_not_effect_verification():
    m = fresh()
    to_dispatched(m)
    with pytest.raises(GuardViolation):
        m.verify_effect(EffectEvidence("verifier-bot", "transport_receipt", "r-1"))
    assert m.state is State.DISPATCHED
    assert last_violation(m)["code"] == "receipt_is_not_effect"


def test_verifier_must_be_independent():
    m = fresh()
    to_dispatched(m)
    with pytest.raises(GuardViolation):
        m.verify_effect(EffectEvidence("dispatcher-bot", "state_readback", "x"))
    assert last_violation(m)["code"] == "verifier_not_independent"


# -- repair needs a fresh, single-use authorization -----------------------
def test_resume_needs_fresh_authorization_and_consumes_it():
    m = fresh()
    to_dispatched(m)
    m.flag_uncertain("observer", "timeout")
    m.begin_repair("Ana Ruiz", "investigating")
    with pytest.raises(GuardViolation):
        m.dispatch("dispatcher-bot")
    m.reauthorize("Raj Patel", "root cause fixed")
    m.dispatch("dispatcher-bot", "resume")
    assert m.state is State.DISPATCHED
    m.flag_uncertain("observer", "again")
    m.begin_repair("Ana Ruiz", "again")
    with pytest.raises(GuardViolation):
        m.dispatch("dispatcher-bot")  # the earlier authorization is spent


def test_reauthorize_only_in_repair():
    m = fresh()
    with pytest.raises(GuardViolation):
        m.reauthorize("Raj Patel", "nope")
    assert last_violation(m)["code"] == "reauthorize_only_in_repair"


# -- named humans ---------------------------------------------------------
@pytest.mark.parametrize("owner", ["team", "model", "agent", ""])
def test_placeholder_owner_refused_even_if_registered(owner):
    with pytest.raises(GuardViolation):
        Machine(owner, HUMANS | {owner})


def test_unregistered_owner_refused():
    with pytest.raises(GuardViolation):
        Machine("Nobody Known", HUMANS)


@pytest.mark.parametrize("approver", ["model", "Nobody Known", ""])
def test_approver_must_be_a_registered_human(approver):
    m = fresh()
    m.submit("proposer-bot")
    with pytest.raises(GuardViolation):
        m.approve(approver, "x")
    assert m.state is State.HUMAN_GATE


# -- happy path and audit -------------------------------------------------
def test_full_path_is_audited_and_verifiable():
    m = fresh()
    to_dispatched(m)
    m.verify_effect(GOOD)
    m.complete("Ana Ruiz")
    assert m.state is State.COMPLETED
    assert m.chain.verify()
    events = [e["event"] for e in m.chain.entries]
    assert events.count("transition") == 5
    assert "authorization" in events


def test_rejection_is_terminal():
    m = fresh()
    m.submit("proposer-bot")
    m.reject("Raj Patel", "out of scope")
    assert m.state is State.REJECTED
    with pytest.raises(GuardViolation):
        m.dispatch("bot")
