"""`freefall accounts --json` and `freefall ping --json`: what the Windows
app's model page reads. Categories and a verdict only, never a key or a CLI's
own output."""

import json

from freefall import accounts, cli


def test_accounts_json_lists_every_cli_with_a_category(monkeypatch, capsys):
    monkeypatch.setattr(
        accounts,
        "detect",
        lambda *a, **k: {"codex": accounts.SIGNED_IN, "claude": accounts.SIGNED_OUT},
    )
    assert cli.main(["accounts", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["accounts"]
    by_id = {r["id"]: r for r in rows}
    assert set(by_id) == {"codex", "claude", "antigravity"}
    assert by_id["codex"] == {
        "id": "codex",
        "account": "ChatGPT",
        "binary": "codex",
        "state": "signed-in",
        "usable": True,
    }
    assert by_id["claude"]["state"] == "signed-out" and by_id["claude"]["usable"] is False
    # Not answered: missing, never a guess.
    assert by_id["antigravity"]["state"] == accounts.MISSING


def test_accounts_plain_output_says_what_a_sign_in_is_used_for(monkeypatch, capsys):
    monkeypatch.setattr(accounts, "detect", lambda *a, **k: {"codex": accounts.SIGNED_IN})
    assert cli.main(["accounts"]) == 0
    out = capsys.readouterr().out
    assert "ChatGPT (codex): signed in; use provider chatgpt:" in out


def test_ping_json_reports_the_verdict_and_exit_code(capsys):
    assert cli.main(["ping", "--spec", "fake:demo", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["spec"] == "fake:demo" and got["ok"] is True and got["message"].startswith("ok")


def test_a_failed_ping_exits_1_with_plain_words(monkeypatch, capsys):
    async def fail(spec, cfg):
        return False, "FAIL ProviderError: model not found"

    monkeypatch.setattr(cli, "_ping", fail)
    assert cli.main(["ping", "--spec", "ollama:nope", "--json"]) == 1
    got = json.loads(capsys.readouterr().out)
    assert got == {"spec": "ollama:nope", "ok": False, "message": "FAIL ProviderError: model not found"}
