import json
import os
from pathlib import Path
import subprocess
import time

import pytest

from repo_router import refresh, staleness


def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "ROUTER.md").write_text("## Directories\n## Important Files\n- absent.py — old\n- lost.py — old\n", encoding="utf-8")
    (tmp_path / "base.py").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "ROUTER.md", "base.py"], cwd=tmp_path, check=True)
    staleness.write_snapshot(tmp_path, ["base.py"])
    return tmp_path


def git_passthrough(monkeypatch, fake):
    real = subprocess.run
    def routed(args, *a, **kw):
        if args and args[0] == "git":
            return real(args, *a, **kw)
        return fake(args, *a, **kw)
    monkeypatch.setattr(refresh.subprocess, "run", routed)


@pytest.mark.parametrize("host,expected", [
    ("claude", ["/cli/claude", "-p", "PROMPT", "--model", "haiku", "--permission-mode", "dontAsk", "--tools", "Read,Glob,Grep,Edit,Write", "--allowedTools", "Read,Glob,Grep,Edit(ROUTER.md),Write(ROUTER.md),Edit(**/ROUTER.md),Write(**/ROUTER.md)"]),
    ("codex", ["/cli/codex", "exec", "-m", "gpt-6-luna", "--sandbox", "workspace-write", "PROMPT"]),
])
def test_command_exact(monkeypatch, host, expected):
    monkeypatch.setattr(refresh.shutil, "which", lambda name: "/cli/" + name)
    assert refresh.build_command(host, refresh.fixer_model(host), "PROMPT") == expected


@pytest.mark.parametrize("host,default", [("claude", "haiku"), ("codex", "gpt-6-luna")])
def test_model_override(monkeypatch, host, default):
    monkeypatch.delenv("GIT_GPS_FIXER_MODEL", raising=False)
    assert refresh.fixer_model(host) == default
    monkeypatch.setenv("GIT_GPS_FIXER_MODEL", "custom")
    assert refresh.fixer_model(host) == "custom"


def test_runner_command_env_cwd_snapshot_and_last_run(tmp_path, monkeypatch):
    root = repo(tmp_path)
    monkeypatch.setattr(refresh.shutil, "which", lambda _: "/cli/claude")
    calls = []
    def fake(args, **kwargs):
        calls.append((args, kwargs))
        (root / "ROUTER.md").write_text("## Directories\n## Important Files\n", encoding="utf-8")
        return subprocess.CompletedProcess(args, 0)
    git_passthrough(monkeypatch, fake)
    assert refresh.refresh_routers(str(root), "claude") == 0
    args, kwargs = calls[0]
    assert args[0] == "/cli/claude" and args[1:2] == ["-p"]
    assert kwargs["cwd"] == root and kwargs["env"]["GIT_GPS_FIXER"] == "1"
    assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["timeout"] == 600
    assert json.loads((staleness.gitgps_dir(root) / "snapshot.json").read_text()) == ["base.py"]
    record = json.loads((staleness.gitgps_dir(root) / "last-run.json").read_text())
    assert record["findings_hash"] == staleness.findings_hash({"missing": [], "new": []})
    assert record["exit_status"] == 0
    assert not (staleness.gitgps_dir(root) / "fixer.lock").exists()


def test_codex_invocation_and_partial_fix_records_remaining_findings(tmp_path, monkeypatch):
    root = repo(tmp_path)
    monkeypatch.setattr(refresh.shutil, "which", lambda name: "/cli/" + name)
    calls = []
    def fake(args, **kwargs):
        calls.append(args)
        (root / "ROUTER.md").write_text("## Directories\n## Important Files\n- lost.py — old\n", encoding="utf-8")
        return subprocess.CompletedProcess(args, 0)
    git_passthrough(monkeypatch, fake)
    assert refresh.refresh_routers(str(root), "codex") == 0
    assert calls[0][0:6] == ["/cli/codex", "exec", "-m", "gpt-6-luna", "--sandbox", "workspace-write"]
    record = json.loads((staleness.gitgps_dir(root) / "last-run.json").read_text())
    remaining = staleness.check_staleness(root)
    assert record["findings_hash"] == staleness.findings_hash(remaining)
    assert remaining["missing"] == [{"router": "ROUTER.md", "entry": "lost.py"}]


@pytest.mark.parametrize("status", [7, 124, 126])
def test_failure_record_and_no_snapshot_write(tmp_path, monkeypatch, status):
    root = repo(tmp_path)
    old_snapshot = json.loads((staleness.gitgps_dir(root) / "snapshot.json").read_text())
    monkeypatch.setattr(refresh.shutil, "which", lambda _: "/cli/claude")
    def fake(args, **kwargs):
        if status == 124:
            raise subprocess.TimeoutExpired(args, 600)
        if status == 126:
            raise OSError("launch failed")
        return subprocess.CompletedProcess(args, status)
    git_passthrough(monkeypatch, fake)
    assert refresh.refresh_routers(str(root), "claude") == status
    assert json.loads((staleness.gitgps_dir(root) / "snapshot.json").read_text()) == old_snapshot
    record = json.loads((staleness.gitgps_dir(root) / "last-run.json").read_text())
    assert record["findings_hash"] == staleness.findings_hash(staleness.check_staleness(root))
    assert record["exit_status"] == status
    assert not (staleness.gitgps_dir(root) / "fixer.lock").exists()


def test_lock_held_abandoned_and_missing_cli(tmp_path, monkeypatch, capsys):
    root = repo(tmp_path)
    directory = staleness.gitgps_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / "fixer.lock"
    lock.write_text("holder")
    called = []
    monkeypatch.setattr(refresh.shutil, "which", lambda _: called.append(True))
    assert refresh.refresh_routers(str(root), "claude") == 0
    assert lock.exists() and not called
    os.utime(lock, (time.time() - 901, time.time() - 901))
    monkeypatch.setattr(refresh.shutil, "which", lambda _: None)
    assert refresh.refresh_routers(str(root), "claude") == 127
    assert "claude CLI not found" in capsys.readouterr().err
    record = json.loads((directory / "last-run.json").read_text())
    assert record["exit_status"] == 127
    assert not lock.exists()


def test_no_findings_skips_cli(tmp_path, monkeypatch):
    root = repo(tmp_path)
    (root / "ROUTER.md").write_text("## Directories\n## Important Files\n", encoding="utf-8")
    staleness.write_snapshot(root, staleness.candidate_paths(root))
    monkeypatch.setattr(refresh.shutil, "which", lambda _: pytest.fail("CLI lookup unexpected"))
    assert refresh.refresh_routers(str(root), "codex") == 0


def test_lock_released_when_staleness_raises(tmp_path, monkeypatch):
    root = repo(tmp_path)
    monkeypatch.setattr(refresh.staleness, "candidate_paths", lambda _: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        refresh.refresh_routers(str(root), "codex")
    assert not (staleness.gitgps_dir(root) / "fixer.lock").exists()


def test_prompt_mentions_findings_and_scope():
    prompt = refresh.build_prompt({"missing": [{"router": "src/ROUTER.md", "entry": "lost.py"}], "new": ["src/new.py"]})
    assert "lost.py (listed in src/ROUTER.md)" in prompt
    assert "- src/new.py (new)" in prompt
    assert "Fix only these problems, by editing only files named ROUTER.md" in prompt
    assert "## Important Files" in prompt
    assert "Do not change, reword or reorder any other existing entry" in prompt
    assert "never copy these example descriptions" in prompt
    assert "Never read or summarize secrets" in prompt
    assert "Implements the application" not in prompt
