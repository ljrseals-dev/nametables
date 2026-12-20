# Contributing

These are repository conventions. They are not derived from the master prompt's
accountability architecture and are not loaded into agent sessions.

## Commits

```
<type>(<scope>): <summary>

<why, not what>

Gate: ALLOW|CONDITIONAL|DENY|ESCALATE
Owner: <named human>
```

Types: feat, fix, docs, test, refactor, chore, security, lean, agency.
CI rejects a commit without `Gate:` and `Owner:` trailers.

## Pull requests

- Put the master prompt's output contract (section 7) in the PR body.
- A change to `agency/states.py` must change `lean/AgencyInvariants.lean` in the
  same PR. `scripts/check_parity.py` compares the edge sets and fails on any difference.
- A change to `agency/audit.py`, `agency/machine.py` or the Lean file needs the
  security maintainer's review.
- Use synthetic data only. No client data in issues, PRs, fixtures or logs.

## Signing and merging

Agents cannot sign commits. A human maintainer squash-merges and signs.
Protect `main`: one CODEOWNERS approval, CI green, linear history, no force push.

## CI egress

CI needs the network for pip and the Lean toolchain. Those hosts are the only
exceptions, and they are listed in `config/egress_allowlist.txt`. Runtime code
and tests make no outbound calls.

## Running checks locally

```
python -m pytest
python scripts/check_parity.py
cd lean && lake build
```
