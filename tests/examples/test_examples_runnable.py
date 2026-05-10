"""Examples must at least import without error."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EX_DIR = ROOT / "examples"

EXAMPLES = ["run_humor.py", "run_coder.py", "run_rag.py"]


def _import_example(name: str):
    path = EX_DIR / name
    spec = importlib.util.spec_from_file_location(name[:-3], path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_run_humor_imports():
    _import_example("run_humor.py")


def test_run_coder_imports():
    _import_example("run_coder.py")


def test_run_rag_imports():
    _import_example("run_rag.py")


def test_examples_have_main_guard():
    for name in EXAMPLES:
        text = (EX_DIR / name).read_text()
        assert 'if __name__ == "__main__"' in text, f"{name} missing main guard"
