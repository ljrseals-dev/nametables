"""Append-only SHA-256 hash chain, optionally persisted as JSON lines.

Tamper evidence: editing or deleting a middle entry breaks verification.
Truncation of the tail is only detectable against an externally stored anchor
(length, head); store `anchor()` somewhere the chain's writer cannot edit.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple, Optional

GENESIS = "GENESIS"


class AuditError(RuntimeError):
    """The chain on disk or in memory failed verification."""


class Anchor(NamedTuple):
    length: int
    head: str


def _digest(body: dict[str, Any]) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class AuditChain:
    def __init__(self, path: Optional[str | Path] = None):
        self._entries: list[dict[str, Any]] = []
        self._path = Path(path) if path else None
        if self._path and self._path.exists():
            for line in self._path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self._entries.append(json.loads(line))
            if not self.verify():
                raise AuditError(f"audit chain failed verification: {self._path}")

    @property
    def entries(self) -> tuple[dict[str, Any], ...]:
        return tuple(self._entries)

    @property
    def head(self) -> str:
        return self._entries[-1]["hash"] if self._entries else GENESIS

    def anchor(self) -> Anchor:
        return Anchor(len(self._entries), self.head)

    def append(self, event: str, payload: dict[str, Any]) -> str:
        # Normalise to JSON-native values so memory and disk hash identically.
        payload = json.loads(json.dumps(payload, default=str))
        body: dict[str, Any] = {
            "seq": len(self._entries),
            "event": event,
            "payload": payload,
            "prev": self.head,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        body["hash"] = _digest(body)
        if self._path:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(body, sort_keys=True) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        self._entries.append(body)
        return body["hash"]

    def verify(self, anchor: Optional[Anchor] = None) -> bool:
        prev = GENESIS
        for i, entry in enumerate(self._entries):
            body = {k: v for k, v in entry.items() if k != "hash"}
            if entry.get("seq") != i or entry.get("prev") != prev:
                return False
            if entry.get("hash") != _digest(body):
                return False
            prev = entry["hash"]
        if anchor is not None:
            if len(self._entries) < anchor.length:
                return False
            if anchor.length == 0:
                return anchor.head == GENESIS
            return self._entries[anchor.length - 1]["hash"] == anchor.head
        return True
