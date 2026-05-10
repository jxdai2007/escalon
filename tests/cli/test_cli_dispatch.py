"""Unit tests for `escalon` argparse dispatch."""

from __future__ import annotations

import pytest

from escalon.cli import build_parser, main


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


def test_run_requires_agent_and_task(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["run"])
    assert exc.value.code == 2
    err = capsys.readouterr().err.lower()
    assert "agent" in err or "required" in err


def test_run_n_flag_parses_int():
    parser = build_parser()
    args = parser.parse_args(["run", "humor", "humor_nyer", "--n", "7"])
    assert args.n == 7
    assert args.agent == "humor"
    assert args.task == "humor_nyer"


def test_run_n_default_is_5():
    parser = build_parser()
    args = parser.parse_args(["run", "humor", "humor_nyer"])
    assert args.n == 5


def test_run_out_default_is_runs_dir():
    parser = build_parser()
    args = parser.parse_args(["run", "humor", "humor_nyer"])
    assert args.out == "runs/"
