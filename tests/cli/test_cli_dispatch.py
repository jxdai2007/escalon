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


def test_run_emits_introspect_baseline_diagnose_select_execute_winner(capsys, stub_engine_run_loop):
    code = main(["run", "humor", "humor_nyer", "--n", "2"])
    out = capsys.readouterr().out
    assert code == 0, f"exit code {code}; stdout:\n{out}"
    for stage in ("INTROSPECT", "BASELINE", "DIAGNOSE", "SELECT", "EXECUTE", "WINNER"):
        assert f"[{stage}]" in out, f"missing [{stage}] marker. Output:\n{out}"


def test_run_passes_loopconfig_to_engine(stub_engine_run_loop, capsys):
    main(["run", "humor", "humor_nyer", "--n", "3"])
    capsys.readouterr()
    assert len(stub_engine_run_loop) == 1
    cfg = stub_engine_run_loop[0]["cfg"]
    assert cfg.agent.spec.agent_id == "humor"


def test_run_unknown_agent_returns_nonzero(capsys):
    code = main(["run", "frobnicate", "humor_nyer"])
    out = capsys.readouterr().out
    assert code != 0, "unknown agent must return nonzero"
    assert any(
        word in out.lower()
        for word in ("frobnicate", "unknown", "error")
    ), f"expected error mention in output:\n{out}"


def test_bench_emits_baseline_line(capsys, monkeypatch):
    """`escalon bench` emits a [BASELINE] line and exits 0 with stub."""
    async def _fake_run_baseline(spec, rows, *, score_fn, concurrency=5):
        from escalon.orchestrator.runner import BaselineRun
        return BaselineRun(spec=spec, traces=[], scores=[0.5, 0.7], mean_score=0.6)

    import escalon.orchestrator.runner as runner_mod
    monkeypatch.setattr(runner_mod, "run_baseline", _fake_run_baseline)

    code = main(["bench", "humor", "humor_nyer", "--n", "2"])
    assert code == 0, f"exit {code}; out={capsys.readouterr().out}"
    out = capsys.readouterr().out
    assert "[BASELINE]" in out
    assert "0.600" in out or "mu=" in out


def test_bench_unknown_agent_returns_nonzero(capsys):
    code = main(["bench", "frobnicate", "humor_nyer"])
    assert code != 0


def test_matrix_returns_2_with_v1_message(capsys):
    code = main(["matrix", "humor,coder", "humor_nyer,humaneval"])
    assert code == 2
    out = capsys.readouterr().out
    assert "v1.0" in out.lower() or "v1.0" in out
    assert "matrix" in out.lower()


def test_export_returns_2_with_v1_message(capsys):
    code = main(["export", "r_test123"])
    assert code == 2
    out = capsys.readouterr().out
    assert "v1.0" in out.lower() or "v1.0" in out
    assert "export" in out.lower()


def test_serve_calls_uvicorn_with_app_string(monkeypatch):
    captured: dict = {}

    def _fake_uvicorn_run(app, **kw):
        captured["app"] = app
        captured["kw"] = kw

    import uvicorn
    monkeypatch.setattr(uvicorn, "run", _fake_uvicorn_run)

    code = main(["serve", "--port", "9001"])
    assert code == 0
    assert captured["app"] == "escalon.api.main:app"
    assert captured["kw"]["port"] == 9001
    assert captured["kw"]["host"] == "127.0.0.1"


def test_serve_default_port_is_8000(monkeypatch):
    captured: dict = {}
    def _fake(app, **kw):
        captured["kw"] = kw
    import uvicorn
    monkeypatch.setattr(uvicorn, "run", _fake)
    code = main(["serve"])
    assert code == 0
    assert captured["kw"]["port"] == 8000
