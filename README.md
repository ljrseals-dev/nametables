# lean-agency

A guarded responsibility state machine, a tamper-evident audit chain, and gate
adjudication for agent work that must be explainable, evidenced and owned.

- `MASTER_PROMPT.md`: the agent system prompt
- `agency/`: Python runtime (state machine, audit chain, adjudication, review queue, guards)
- `lean/AgencyInvariants.lean`: the allowed transitions as a Lean relation, with proofs
- `scripts/check_parity.py`: fails if Python and Lean disagree on the transitions
- `tests/`: 138 tests, including every forbidden transition

## Quick start

```bash
python -m pytest
python scripts/check_parity.py
```

```python
from agency.machine import Machine, EffectEvidence

humans = {"Ana Ruiz", "Raj Patel"}
m = Machine("Ana Ruiz", humans)
m.submit("proposer-bot")
m.approve("Raj Patel", "scope reviewed")
m.dispatch("dispatcher-bot")
m.verify_effect(EffectEvidence("verifier-bot", "state_readback", "ticket-17"))
m.complete("Ana Ruiz")
assert m.chain.verify()
```

## What changed from the earlier drafts

- One allowed-transition table. Any other move is refused and the refusal is
  written to the audit chain first. The earlier draft let a proposal dispatch
  and let any state be marked verified.
- `effect_verified=True` flags are gone. Verification needs evidence of a kind
  that can show an effect (a bare receipt is refused) from someone other than the dispatcher.
- Authorizations are single-use tokens. Resuming after repair needs a new one.
- A RESOLVED citation must carry the SHA-256 of the content that was read.
- The gate matrix no longer contradicts the rules that force ESCALATE.
- The Lean theorems are about the transition relation, and the parity check
  compares edges, not theorem names.
- Dropped: the "attest Cooperate" commitment check. A boolean attestation proves nothing.

## Status

| Part | State |
|---|---|
| Python runtime and tests | 138 tests pass |
| Parity check | passes (9 transitions) |
| Lean proofs | **not compiled yet**. The authoring environment could not download the Lean toolchain. Run `cd lean && lake build` and fix any error before relying on them. |
| CI workflow | written, not yet run on GitHub |

## Limits

Scores, citation hashes and registry names are inputs. The code checks the
rules, not honesty or identity. The audit chain detects edits and deletions;
detecting tail truncation needs an anchor stored outside the writer's control.
Lean covers which transitions exist, not single-use tokens, evidence kinds or
budgets. This is a reference implementation, not a certified system.
