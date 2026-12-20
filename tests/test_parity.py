import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_script():
    spec = importlib.util.spec_from_file_location(
        "check_parity", ROOT / "scripts" / "check_parity.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_python_and_lean_transition_tables_match():
    assert load_script().main() == 0


def test_parity_detects_a_drifted_edge():
    mod = load_script()
    text = (ROOT / "lean" / "AgencyInvariants.lean").read_text(encoding="utf-8")
    drifted = text.replace("Step .dispatched .uncertain", "Step .dispatched .completed")
    assert mod.lean_edges(drifted) != mod.python_edges()
    assert mod.lean_edges(text) == mod.python_edges()
