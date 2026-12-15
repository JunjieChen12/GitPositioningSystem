import json
from pathlib import Path

import pytest

from repo_router.install_hooks import install_hooks


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


def _read(path):
    return json.loads(path.read_text())


def test_installs_both_hosts_and_quotes_executable(tmp_path, capsys):
    assert install_hooks(executable=str(tmp_path / "bin space" / "git-gps")) == 0
    claude = tmp_path / ".claude/settings.json"
    codex = tmp_path / ".codex/hooks.json"
    assert _read(claude)["hooks"]["UserPromptSubmit"][0]["hooks"][0] == {
        "type": "command", "command": f'"{(tmp_path / "bin space/git-gps").resolve()}" hook --host claude --scope user', "timeout": 120
    }
    codex_group = _read(codex)["hooks"]["UserPromptSubmit"][0]
    assert codex_group["statusMessage"] == "Routing prompt with Git GPS"
    assert "Codex's /hooks menu" in capsys.readouterr().out


def test_idempotent_and_does_not_rewrite_backup(tmp_path, capsys):
    executable = str(tmp_path / "git-gps")
    install_hooks("claude", executable=executable)
    path = tmp_path / ".claude/settings.json"
    old_mtime = path.stat().st_mtime_ns
    old_bytes = path.read_bytes()
    assert install_hooks("claude", executable=executable) == 0
    assert path.read_bytes() == old_bytes
    assert path.stat().st_mtime_ns == old_mtime
    assert "already up to date" in capsys.readouterr().out
    assert not Path(str(path) + ".bak").exists()


def test_replaces_gitgps_and_legacy_entry_with_backup_and_preserves_order(tmp_path):
    directory = tmp_path / "claude"
    directory.mkdir()
    path = directory / "settings.json"
    initial = {"other": 3, "hooks": {"OtherEvent": [{"x": 1}], "UserPromptSubmit": [
        {"matcher": "a", "hooks": [{"type": "command", "command": "keep"},
                                      {"type": "command", "command": '"/old/git-gps" hook --host claude --scope user'}]},
        {"hooks": [{"type": "command", "command": "python3 /repo/gitgps_route.py"}]},
        {"hooks": [{"type": "prompt", "prompt": "keep prompt"}]},
    ]}}
    path.write_text(json.dumps(initial, indent=2) + "\n")
    old = path.read_bytes()
    assert install_hooks("claude", [str(directory)], executable=str(tmp_path / "new git-gps")) == 0
    assert Path(str(path) + ".bak").read_bytes() == old
    updated = _read(path)
    groups = updated["hooks"]["UserPromptSubmit"]
    assert [g.get("matcher") for g in groups] == ["a", None, None]
    assert groups[0]["hooks"] == [{"type": "command", "command": "keep"}]
    assert groups[1]["hooks"] == [{"type": "prompt", "prompt": "keep prompt"}]
    assert len(groups[2]["hooks"]) == 1


def test_uninstall_only_removes_gitgps_and_empty_groups(tmp_path, capsys):
    directory = tmp_path / "codex"
    directory.mkdir()
    path = directory / "hooks.json"
    data = {"preserve": True, "hooks": {"UserPromptSubmit": [
        {"hooks": [{"type": "command", "command": "git-gps hook --host codex --scope user"},
                    {"type": "command", "command": "leave"}]},
        {"hooks": [{"type": "command", "command": "gitgps_route.py"}]},
    ]}}
    path.write_text(json.dumps(data))
    assert install_hooks("codex", codex_dirs=[str(directory)], uninstall=True) == 0
    result = _read(path)
    assert result["preserve"] is True
    assert result["hooks"]["UserPromptSubmit"] == [{"hooks": [{"type": "command", "command": "leave"}]}]


def test_malformed_file_errors_but_processes_other_host(tmp_path, capsys):
    claude = tmp_path / "bad/settings.json"
    claude.parent.mkdir()
    claude.write_text("[not an object]")
    before = claude.read_bytes()
    assert install_hooks("all", [str(claude.parent)], [str(tmp_path / "good")], executable="/bin/git-gps") == 1
    assert claude.read_bytes() == before
    assert (tmp_path / "good/hooks.json").exists()
    assert f"{claude}: error" in capsys.readouterr().out


def test_environment_and_repeated_directory_targets(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "env-claude"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "env-codex"))
    install_hooks("all", executable="/bin/git-gps")
    assert (tmp_path / "env-claude/settings.json").exists()
    assert (tmp_path / "env-codex/hooks.json").exists()
    install_hooks("claude", [str(tmp_path / "c1"), str(tmp_path / "c2")], executable="/bin/git-gps")
    install_hooks("codex", codex_dirs=[str(tmp_path / "x1"), str(tmp_path / "x2")], executable="/bin/git-gps")
    for path in (tmp_path / "c1/settings.json", tmp_path / "c2/settings.json", tmp_path / "x1/hooks.json", tmp_path / "x2/hooks.json"):
        assert path.exists()


def test_worktree_and_missing_key_warnings_and_trust_reminder(tmp_path, capsys):
    install_hooks("codex", codex_dirs=[str(tmp_path / "codex")], executable="/worktrees/dead/bin/git-gps")
    captured = capsys.readouterr()
    assert "checkout that may be deleted" in captured.err
    assert "OPENROUTER_API_KEY is unset" in captured.err
    assert "Codex's /hooks menu" in captured.out
    assert "secret" not in captured.out + captured.err


def test_nonempty_api_key_value_is_never_printed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret-value-must-not-appear")
    install_hooks("claude", executable="/bin/git-gps")
    assert "secret-value-must-not-appear" not in capsys.readouterr().out + capsys.readouterr().err
