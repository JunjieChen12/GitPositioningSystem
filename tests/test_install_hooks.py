import json
import os
from pathlib import Path
import sys

import pytest

from repo_router.install_hooks import install_hooks


EXECUTABLE = "/tmp/git-gps"


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


def _read(path):
    return json.loads(path.read_text())


def test_installs_both_hosts_and_quotes_executable(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert install_hooks(
        executable=str(tmp_path / "bin space" / "git-gps")
    ) == 0
    claude = tmp_path / ".claude/settings.json"
    codex = tmp_path / ".codex/hooks.json"
    assert _read(claude)["hooks"]["UserPromptSubmit"][0]["hooks"][0] == {
        "type": "command",
        "command": f'"{(tmp_path / "bin space/git-gps").resolve()}" hook --host claude --scope user',
        "timeout": 120,
    }
    codex_group = _read(codex)["hooks"]["UserPromptSubmit"][0]
    assert "statusMessage" not in codex_group
    assert codex_group["hooks"][0] == {
        "type": "command",
        "command": f'"{(tmp_path / "bin space/git-gps").resolve()}" hook --host codex --scope user',
        "timeout": 120,
        "statusMessage": "Routing prompt with Git GPS",
    }
    captured = capsys.readouterr()
    assert "installed" in captured.out
    assert "Codex's /hooks menu" in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("host", "directory_name", "filename"),
    [
        ("claude", "claude", "settings.json"),
        ("codex", "codex", "hooks.json"),
    ],
)
def test_idempotence_preserves_files_and_existing_backup(
    tmp_path, monkeypatch, capsys, host, directory_name, filename
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    directory = tmp_path / directory_name
    directory.mkdir()
    path = directory / filename
    path.write_text('{"existing": true}\n')
    assert install_hooks(
        host,
        claude_dirs=[str(directory)] if host == "claude" else None,
        codex_dirs=[str(directory)] if host == "codex" else None,
        executable=EXECUTABLE,
    ) == 0

    backup = Path(str(path) + ".bak")
    assert backup.read_text() == '{"existing": true}\n'
    backup_bytes = backup.read_bytes()
    backup_mtime = backup.stat().st_mtime_ns
    current_bytes = path.read_bytes()
    current_mtime = path.stat().st_mtime_ns

    assert install_hooks(
        host,
        claude_dirs=[str(directory)] if host == "claude" else None,
        codex_dirs=[str(directory)] if host == "codex" else None,
        executable=EXECUTABLE,
    ) == 0
    assert path.read_bytes() == current_bytes
    assert path.stat().st_mtime_ns == current_mtime
    assert backup.read_bytes() == backup_bytes
    assert backup.stat().st_mtime_ns == backup_mtime
    captured = capsys.readouterr()
    assert captured.out.count("already up to date") == 1
    assert "installed" in captured.out
    assert captured.err == ""


def test_replaces_only_gitgps_entry_and_preserves_order(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    directory = tmp_path / "claude"
    directory.mkdir()
    path = directory / "settings.json"
    before = {"label": "before", "hooks": [{"type": "command", "command": "keep-before"}]}
    gitgps = {"label": "old-gps", "hooks": [{"type": "command", "command": "python3 /repo/gitgps_route.py"}]}
    after = {"label": "after", "hooks": [{"type": "prompt", "prompt": "keep-after"}]}
    initial = {
        "other": {"preserve": True},
        "hooks": {
            "UserPromptSubmit": [before, gitgps, after],
            "PreToolUse": [{"matcher": "x", "hooks": [{"type": "command", "command": "leave"}]}],
        },
        "tail": [1, 2],
    }
    path.write_text(json.dumps(initial, indent=2) + "\n")

    assert install_hooks(
        "claude", claude_dirs=[str(directory)], executable=EXECUTABLE
    ) == 0
    updated = _read(path)
    groups = updated["hooks"]["UserPromptSubmit"]
    assert list(updated) == ["other", "hooks", "tail"]
    assert list(updated["hooks"]) == ["UserPromptSubmit", "PreToolUse"]
    assert groups[0] == before
    assert groups[1] == after
    assert len(groups) == 3
    assert groups[2]["hooks"][0]["command"] == (
        f'"{os.path.abspath(EXECUTABLE)}" hook --host claude --scope user'
    )
    assert updated["hooks"]["PreToolUse"] == initial["hooks"]["PreToolUse"]
    captured = capsys.readouterr()
    assert "installed" in captured.out
    assert captured.err == ""


def test_explicit_directories_do_not_create_default_directories(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    claude_dir = tmp_path / "accounts/claude"
    codex_dir = tmp_path / "accounts/codex"
    assert install_hooks(
        "all",
        claude_dirs=[str(claude_dir)],
        codex_dirs=[str(codex_dir)],
        executable=EXECUTABLE,
    ) == 0
    assert (claude_dir / "settings.json").exists()
    assert (codex_dir / "hooks.json").exists()
    assert not (tmp_path / ".claude").exists()
    assert not (tmp_path / ".codex").exists()
    captured = capsys.readouterr()
    assert captured.out.count("installed") == 2
    assert captured.err == ""


def test_environment_and_repeated_directory_targets(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    claude_env = tmp_path / "env-claude"
    codex_env = tmp_path / "env-codex"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude_env))
    monkeypatch.setenv("CODEX_HOME", str(codex_env))
    assert install_hooks(executable=EXECUTABLE) == 0
    assert (claude_env / "settings.json").exists()
    assert (codex_env / "hooks.json").exists()

    claude_dirs = [tmp_path / "c1", tmp_path / "c2"]
    codex_dirs = [tmp_path / "x1", tmp_path / "x2"]
    assert install_hooks(
        "claude", claude_dirs=[str(path) for path in claude_dirs], executable=EXECUTABLE
    ) == 0
    assert install_hooks(
        "codex", codex_dirs=[str(path) for path in codex_dirs], executable=EXECUTABLE
    ) == 0
    assert all((path / "settings.json").exists() for path in claude_dirs)
    assert all((path / "hooks.json").exists() for path in codex_dirs)
    captured = capsys.readouterr()
    assert captured.out.count("installed") == 6
    assert captured.err == ""


@pytest.mark.parametrize(
    ("filename", "contents", "reason"),
    [
        ("invalid-json", b"{ definitely not json", "invalid JSON"),
        ("top-level-list", b"[1, 2]", "top-level JSON value must be an object"),
        ("hooks-list", b'{"hooks": []}', "hooks must be an object"),
        (
            "event-string",
            b'{"hooks": {"UserPromptSubmit": "wrong"}}',
            "hooks.UserPromptSubmit must be a list",
        ),
    ],
)
def test_bad_targets_are_untouched_and_other_target_installs(
    tmp_path, monkeypatch, capsys, filename, contents, reason
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    bad_dir = tmp_path / filename
    bad_dir.mkdir()
    bad_path = bad_dir / "settings.json"
    bad_path.write_bytes(contents)
    other_dir = tmp_path / "good"

    assert install_hooks(
        "all",
        claude_dirs=[str(bad_dir)],
        codex_dirs=[str(other_dir)],
        executable=EXECUTABLE,
    ) == 1
    assert bad_path.read_bytes() == contents
    assert (other_dir / "hooks.json").exists()
    captured = capsys.readouterr()
    assert f"{bad_path}: error: {reason}" in captured.out
    assert f"{other_dir / 'hooks.json'}: installed" in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("filename", "contents", "reason"),
    [
        ("hooks-list", b'{"hooks": []}', "hooks must be an object"),
        (
            "event-string",
            b'{"hooks": {"UserPromptSubmit": "wrong"}}',
            "hooks.UserPromptSubmit must be a list",
        ),
    ],
)
def test_wrong_type_containers_are_errors_during_uninstall_and_continue(
    tmp_path, monkeypatch, capsys, filename, contents, reason
):
    bad_dir = tmp_path / filename
    bad_dir.mkdir()
    bad_path = bad_dir / "settings.json"
    bad_path.write_bytes(contents)
    codex_dir = tmp_path / "codex"
    codex_dir.mkdir()
    codex_path = codex_dir / "hooks.json"
    codex_path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [
        {"hooks": [{"type": "command", "command": '"/old/git-gps" hook --host codex --scope user'}]}
    ]}}))

    assert install_hooks(
        "all",
        claude_dirs=[str(bad_dir)],
        codex_dirs=[str(codex_dir)],
        uninstall=True,
        executable=EXECUTABLE,
    ) == 1
    assert bad_path.read_bytes() == contents
    assert _read(codex_path)["hooks"]["UserPromptSubmit"] == []
    captured = capsys.readouterr()
    assert f"{bad_path}: error: {reason}" in captured.out
    assert f"{codex_path}: removed" in captured.out
    assert captured.err == ""


def test_uninstall_reports_removed_nothing_and_missing_without_rewrite(
    tmp_path, monkeypatch, capsys
):
    claude_dir = tmp_path / "claude"
    codex_dir = tmp_path / "codex"
    missing_dir = tmp_path / "missing"
    claude_dir.mkdir()
    codex_dir.mkdir()
    claude_path = claude_dir / "settings.json"
    codex_path = codex_dir / "hooks.json"
    claude_path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [
        {"hooks": [{"type": "command", "command": '"/old/git-gps" hook --host claude --scope user'}]},
        {"hooks": [{"type": "command", "command": "leave"}]},
    ]}}))
    codex_bytes = b'{"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "leave"}]}]}}\n'
    codex_path.write_bytes(codex_bytes)
    codex_mtime = codex_path.stat().st_mtime_ns

    assert install_hooks(
        "all",
        claude_dirs=[str(claude_dir)],
        codex_dirs=[str(codex_dir)],
        uninstall=True,
        executable=EXECUTABLE,
    ) == 0
    assert install_hooks(
        "claude",
        claude_dirs=[str(missing_dir)],
        uninstall=True,
        executable=EXECUTABLE,
    ) == 0
    assert _read(claude_path)["hooks"]["UserPromptSubmit"] == [
        {"hooks": [{"type": "command", "command": "leave"}]}
    ]
    assert codex_path.read_bytes() == codex_bytes
    assert codex_path.stat().st_mtime_ns == codex_mtime
    assert not Path(str(codex_path) + ".bak").exists()
    assert not (missing_dir / "settings.json").exists()
    captured = capsys.readouterr()
    assert f"{claude_path}: removed" in captured.out
    assert f"{codex_path}: nothing to remove" in captured.out
    assert f"{missing_dir / 'settings.json'}: nothing to remove" in captured.out
    assert captured.err == ""


def test_preexisting_empty_group_survives_install_and_uninstall(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    directory = tmp_path / "claude"
    directory.mkdir()
    path = directory / "settings.json"
    empty_group = {"name": "pre-existing", "hooks": []}
    path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [empty_group]}}) + "\n")

    assert install_hooks(
        "claude", claude_dirs=[str(directory)], executable=EXECUTABLE
    ) == 0
    assert _read(path)["hooks"]["UserPromptSubmit"][0] == empty_group
    assert install_hooks(
        "claude", claude_dirs=[str(directory)], uninstall=True, executable=EXECUTABLE
    ) == 0
    assert _read(path)["hooks"]["UserPromptSubmit"] == [empty_group]
    captured = capsys.readouterr()
    assert f"{path}: installed" in captured.out
    assert f"{path}: removed" in captured.out
    assert captured.err == ""


def test_api_key_is_only_checked_for_presence_and_never_written(tmp_path, monkeypatch, capsys):
    secret = "sk-test-secret-123"
    monkeypatch.setenv("OPENROUTER_API_KEY", secret)
    directory = tmp_path / "claude"
    assert install_hooks(
        "claude", claude_dirs=[str(directory)], executable=EXECUTABLE
    ) == 0
    written = [path.read_text() for path in tmp_path.rglob("*") if path.is_file()]
    captured = capsys.readouterr()
    assert "OPENROUTER_API_KEY is not set" not in captured.err
    assert secret not in captured.out + captured.err
    assert all(secret not in contents for contents in written)
    assert captured.out.count("installed") == 1


@pytest.mark.parametrize("api_key", [None, ""])
def test_unset_or_empty_api_key_warns_without_printing_value(
    tmp_path, monkeypatch, capsys, api_key
):
    if api_key is None:
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    else:
        monkeypatch.setenv("OPENROUTER_API_KEY", api_key)
    assert install_hooks(
        "claude", claude_dirs=[str(tmp_path / "claude")], executable=EXECUTABLE
    ) == 0
    captured = capsys.readouterr()
    assert captured.err == "Warning: OPENROUTER_API_KEY is not set here; the hook does not read ~/.bashrc, so put the key in ~/.config/git-gps/openrouter-key (chmod 600).\n"
    assert f"{tmp_path / 'claude/settings.json'}: installed" in captured.out
    assert captured.out.count("installed") == 1
    assert "secret" not in captured.out + captured.err


def test_worktree_warning_and_codex_trust_reminder(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert install_hooks(
        "codex",
        codex_dirs=[str(tmp_path / "codex")],
        executable="/worktrees/deleted/bin/git-gps",
    ) == 0
    captured = capsys.readouterr()
    assert "checkout that may be deleted" in captured.err
    assert "Codex's /hooks menu" in captured.out
    assert "OPENROUTER_API_KEY is not set" not in captured.err


def test_home_lookup_failure_reports_one_target_and_continues(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    def fail_home():
        raise RuntimeError("home unavailable")

    monkeypatch.setattr(Path, "home", fail_home)
    codex_dir = tmp_path / "codex"
    assert install_hooks(
        "all", codex_dirs=[str(codex_dir)], executable=EXECUTABLE
    ) == 1
    assert (codex_dir / "hooks.json").exists()
    captured = capsys.readouterr()
    assert "~/.claude/settings.json: error: could not determine home directory" in captured.out
    assert f"{codex_dir / 'hooks.json'}: installed" in captured.out
    assert captured.err == ""


def test_injected_executable_is_absolute_without_existence_or_path_lookup(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr("repo_router.install_hooks.shutil.which", lambda _: pytest.fail("PATH lookup used"))
    relative = "missing/bin/git-gps"
    assert install_hooks(
        "claude", claude_dirs=[str(tmp_path / "claude")], executable=relative
    ) == 0
    command = _read(tmp_path / "claude/settings.json")["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
    assert command.startswith(f'"{os.path.abspath(relative)}" hook')
    captured = capsys.readouterr()
    assert "installed" in captured.out
    assert captured.err == ""


def test_running_git_gps_argv0_is_used_without_path_lookup(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    executable = tmp_path / "bin/git-gps"
    executable.parent.mkdir()
    executable.write_text("not required to execute")
    monkeypatch.setattr(sys, "argv", [str(executable)])
    monkeypatch.setattr("repo_router.install_hooks.shutil.which", lambda _: pytest.fail("PATH lookup used"))
    directory = tmp_path / "claude"
    assert install_hooks("claude", claude_dirs=[str(directory)]) == 0
    command = _read(directory / "settings.json")["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
    assert command.startswith(f'"{executable.resolve()}" hook')
    captured = capsys.readouterr()
    assert "installed" in captured.out
    assert captured.err == ""


def test_python_module_argv_without_git_gps_on_path_fails_without_writes(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "some" / "__main__.py")])
    claude_dir = tmp_path / "claude"
    codex_dir = tmp_path / "codex"
    assert install_hooks(
        "all",
        claude_dirs=[str(claude_dir)],
        codex_dirs=[str(codex_dir)],
    ) == 1
    assert not claude_dir.exists()
    assert not codex_dir.exists()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "git-gps: error: could not locate git-gps executable\n"
