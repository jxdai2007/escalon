"""Unit tests for `escalon` argparse dispatch."""

from __future__ import annotations

import pytest

from escalon.cli import build_parser, main


def _run(argv: list[str], capsys) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_help_lists_all_subcommands(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    for verb in ("run", "bench", "matrix", "export", "serve"):
        assert verb in out, f"{verb!r} missing from --help"


def test_version_prints(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("escalon ")


def test_no_args_prints_help_and_exits_2(capsys):
    code = main([])
    assert code == 2
    out = capsys.readouterr().out
    assert "usage:" in out.lower()


def test_unknown_subcommand_errors(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["frobnicate"])
    assert exc.value.code == 2
