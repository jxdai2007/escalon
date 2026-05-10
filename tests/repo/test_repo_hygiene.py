"""Repo-structural tests: enforce shape committed in v0.2.0."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _git_tracked(pattern: str) -> list[str]:
    """Return git-tracked paths matching pattern; empty if none. Robust against
    untracked files created by parallel tools (Impeccable, claude-flow etc.)."""
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", pattern],
        capture_output=True, text=True,
    ).stdout.strip()
    return [line for line in out.splitlines() if line]


def test_no_escalon_web_tracked():
    """escalon-web/ must not be tracked by git. Local untracked recreation by
    other tools (Impeccable etc.) is OK — those won't merge."""
    tracked = _git_tracked("escalon-web/**")
    assert tracked == [], f"escalon-web/ files tracked by git: {tracked[:5]}"


def test_no_escalon_web_imports_in_src():
    out = subprocess.run(
        ["grep", "-rn", "escalon_web\\|escalon-web", str(ROOT / "src")],
        capture_output=True, text=True,
    ).stdout.strip()
    assert out == "", f"unexpected references:\n{out}"


def test_no_demo_pngs_tracked():
    """No PNG screenshots tracked at repo root (under-dir PNGs OK — e.g. qa-reports)."""
    root_pngs = [p for p in _git_tracked("*.png") if "/" not in p]
    assert root_pngs == [], f"PNGs tracked at root: {root_pngs}"


def test_pyproject_has_escalon_script():
    py = (ROOT / "pyproject.toml").read_text()
    assert 'escalon = "escalon.cli:main"' in py


def test_no_stray_dbs_tracked():
    """No databases / Impeccable artifacts / lock files tracked at root."""
    bad = []
    for pattern in ("*.db", "*.sqlite", "agentdb.rvf", "agentdb.rvf.lock",
                    ".impeccable-live*.json", "skills-lock*.json"):
        bad.extend(_git_tracked(pattern))
    assert bad == [], f"stray artifacts tracked: {bad}"


def test_readme_has_no_fellowship_word():
    text = (ROOT / "README.md").read_text().lower()
    assert "fellowship" not in text
    assert "lux capital" not in text


def test_roadmap_has_no_fellowship_word():
    rm = ROOT / "ROADMAP.md"
    if not rm.exists():
        # Roadmap may not exist yet at the time hygiene tests are first written.
        return
    text = rm.read_text().lower()
    assert "fellowship" not in text
    assert "lux capital" not in text


def test_la_hacks_only_in_authors_section_of_readme():
    text = (ROOT / "README.md").read_text()
    lines = text.splitlines()
    authors_idx = None
    for i, line in enumerate(lines):
        if re.match(r"^#+\s*Authors", line, re.IGNORECASE):
            authors_idx = i
            break
    if authors_idx is None:
        # README may not have Authors section yet (T27); skip until rewrite.
        return
    pre = "\n".join(lines[:authors_idx]).lower()
    assert "la hacks" not in pre, "'LA Hacks' must appear only in Authors section"
