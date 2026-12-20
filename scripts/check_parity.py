"""Fail if the Python transition table and the Lean `Step` relation differ.

Compares edge sets, not names: a theorem with the right name and the wrong
edges does not pass.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agency.states import ALLOWED  # noqa: E402

STEP_LINE = re.compile(
    r"^\s*\|\s*\w+\s*:\s*Step\s+\.(\w+)\s+\.(\w+)\s*$", re.MULTILINE
)


def camel_to_upper(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


def lean_edges(text: str) -> set[tuple[str, str]]:
    return {(camel_to_upper(a), camel_to_upper(b)) for a, b in STEP_LINE.findall(text)}


def python_edges() -> set[tuple[str, str]]:
    return {(a.name, b.name) for a, b in ALLOWED}


def main() -> int:
    lean_path = ROOT / "lean" / "AgencyInvariants.lean"
    lean = lean_edges(lean_path.read_text(encoding="utf-8"))
    py = python_edges()
    if not lean:
        print("FAIL: no Step constructors found in the Lean file")
        return 1
    only_py, only_lean = sorted(py - lean), sorted(lean - py)
    if only_py or only_lean:
        print("FAIL: transition tables differ")
        for e in only_py:
            print(f"  only in Python: {e[0]} -> {e[1]}")
        for e in only_lean:
            print(f"  only in Lean:   {e[0]} -> {e[1]}")
        return 1
    print(f"OK: {len(py)} transitions match between Python and Lean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
