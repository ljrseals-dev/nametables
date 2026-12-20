import json

import pytest

from agency.audit import AuditChain, AuditError


def build(path, n=4):
    chain = AuditChain(path)
    for i in range(n):
        chain.append("event", {"i": i})
    return chain


def test_chain_verifies_and_reloads(tmp_path):
    p = tmp_path / "audit.jsonl"
    chain = build(p)
    assert chain.verify()
    again = AuditChain(p)
    assert again.head == chain.head
    assert len(again.entries) == 4


def test_edited_entry_is_detected_on_load(tmp_path):
    p = tmp_path / "audit.jsonl"
    build(p)
    lines = p.read_text().splitlines()
    entry = json.loads(lines[1])
    entry["payload"]["i"] = 99
    lines[1] = json.dumps(entry, sort_keys=True)
    p.write_text("\n".join(lines) + "\n")
    with pytest.raises(AuditError):
        AuditChain(p)


def test_deleted_middle_entry_is_detected(tmp_path):
    p = tmp_path / "audit.jsonl"
    build(p)
    lines = p.read_text().splitlines()
    del lines[1]
    p.write_text("\n".join(lines) + "\n")
    with pytest.raises(AuditError):
        AuditChain(p)


def test_tail_truncation_needs_an_anchor(tmp_path):
    p = tmp_path / "audit.jsonl"
    chain = build(p)
    anchor = chain.anchor()
    lines = p.read_text().splitlines()
    p.write_text("\n".join(lines[:-1]) + "\n")
    truncated = AuditChain(p)
    assert truncated.verify()  # internally consistent...
    assert not truncated.verify(anchor)  # ...but shorter than the anchor says


def test_anchor_accepts_the_honest_chain(tmp_path):
    chain = build(tmp_path / "audit.jsonl")
    assert chain.verify(chain.anchor())


def test_in_memory_chain_hashes_match_disk_form(tmp_path):
    p = tmp_path / "audit.jsonl"
    chain = AuditChain(p)
    chain.append("e", {"when": "now", "n": 1})
    assert AuditChain(p).head == chain.head
