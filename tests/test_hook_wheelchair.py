import io
import json
import os
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from repo_router import hook
from repo_router.cli import main


@pytest.mark.parametrize("prompt,expected", [
    ("[wc:role] Role: worker\nRead prompt\n\nDo the work", "Do the work"),
    ("[wc:assistant] do it", "do it"),
    ("[wc:project-lead] do it", "do it"),
    ("task\n[wc:follow-through]\nnotes", "task"),
    ("task\n[wc:style]\nstyle notes", "task"),
    (" \n ", ""),
])
def test_prompt_normalisation(prompt, expected):
    assert hook._normalise_prompt(prompt) == expected


@pytest.mark.parametrize("prompt", ["[wc:aside control details", "[card status] note"])
def test_normalised_internal_prompt_is_skipped(tmp_path, monkeypatch, capsys, prompt):
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({"prompt": prompt, "cwd": str(tmp_path)})))
    run = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    run.assert_not_called()
    assert capsys.readouterr().out == ""


def _write_config(path, command):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": command}
    ]}]}}))


@pytest.mark.parametrize("host,env_name,default_dir,repo_rel", [
    ("claude", "CLAUDE_CONFIG_DIR", ".claude", ".claude/settings.json"),
    ("codex", "CODEX_HOME", ".codex", ".codex/hooks.json"),
])
def test_registration_detection_and_scope(tmp_path, monkeypatch, host, env_name, default_dir, repo_rel):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv(env_name, raising=False)
    user_file = home / default_dir / ("settings.json" if host == "claude" else "hooks.json")
    _write_config(user_file, '"/opt/git-gps" hook --host ' + host + " --scope user")
    repo_file = tmp_path / "repo" / repo_rel
    _write_config(repo_file, 'git-gps hook --host ' + host)
    assert hook._registered(hook._user_config(host), user_scope=True)
    assert hook._registered(hook._repo_config(tmp_path / "repo", host))
    user_file.write_text("{")
    assert not hook._registered(hook._user_config(host), user_scope=True)


def test_hook_cli_routes_through_packaged_main(monkeypatch):
    called = []
    monkeypatch.setattr(hook, "main", lambda args: called.append(args) or 0)
    assert main(["hook", "--host", "codex", "--scope", "user"]) == 0
    assert called == [["--host", "codex", "--scope", "user"]]


def test_wheelchair_missing_router_is_silent_and_does_not_discover(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({"prompt": "task", "cwd": str(repo)})))
    run = Mock(return_value=subprocess.CompletedProcess([], 0, str(repo) + "\n", ""))
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "codex"]) == 0
    assert run.call_count == 1
    assert capsys.readouterr().out == ""
