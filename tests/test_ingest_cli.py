import pytest

import scripts.ingest_cli as cli_module


def test_main_prints_wrote_line_and_returns_zero_on_ok(monkeypatch, capsys):
    monkeypatch.setattr(
        cli_module,
        "ingest",
        lambda ref, **kw: {"status": "ok", "celex": "32015L2366", "qa_status": "unreviewed",
                     "path": "output/ondemand/32015L2366.json", "error": None},
    )

    code = cli_module.main(["Directive (EU) 2015/2366"])

    assert code == 0
    out = capsys.readouterr().out
    assert "wrote: output/ondemand/32015L2366.json" in out
    assert "celex=32015L2366" in out
    assert "qa_status=unreviewed" in out


def test_main_prints_error_and_returns_nonzero_on_blocked(monkeypatch, capsys):
    monkeypatch.setattr(
        cli_module,
        "ingest",
        lambda ref, **kw: {"status": "blocked", "celex": "32015L2366", "qa_status": None,
                     "path": None, "error": "waf did not resolve"},
    )

    code = cli_module.main(["32015L2366"])

    assert code != 0
    err = capsys.readouterr().err
    assert "blocked" in err
    assert "waf did not resolve" in err


def test_main_returns_nonzero_with_no_args(capsys):
    code = cli_module.main([])

    assert code != 0
    assert "usage" in capsys.readouterr().err


def test_help_and_unknown_flag_do_no_work(monkeypatch, capsys):
    monkeypatch.setattr(cli_module, "ingest", lambda *a, **k: pytest.fail("ingest must not run"))
    assert cli_module.main(["--help"]) == 0
    assert cli_module.main(["32015L2366", "--bogus"]) == 2
