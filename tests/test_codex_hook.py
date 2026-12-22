"""Hook tests mock every subprocess; no hosted service is contacted."""

import importlib.util
import io
import json
from pathlib import Path
import os
import runpy
import subprocess
import sys
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".codex/hooks/gitgps_route.py"
REAL_RUN = subprocess.run
spec = importlib.util.spec_from_file_location("gitgps_hook", SCRIPT)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def test_script_entry_point_passes_host_argument():
    test_env = {key: value for key, value in os.environ.items()
                if key not in ("GIT_GPS_FIXER", "WHEELCHAIR_SESSION_TOKEN")}
    result = REAL_RUN(
        [sys.executable, str(SCRIPT), "--host", "bogus"],
        input='{"prompt":"x","cwd":"/nonexistent"}',
        capture_output=True, text=True, timeout=30,
        env=test_env,
    )
    assert result.returncode == 0
    assert "unknown --host" in result.stderr


def test_script_entry_point_is_silent_when_fixer_marker_is_set():
    result = REAL_RUN(
        [sys.executable, str(SCRIPT), "--host", "bogus"],
        input='{"prompt":"x","cwd":"/nonexistent"}',
        capture_output=True, text=True, timeout=30,
        env={**os.environ, "GIT_GPS_FIXER": "1", "WHEELCHAIR_SESSION_TOKEN": ""},
    )
    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""


def test_script_main_block_passes_host_to_fixer(monkeypatch, tmp_path):
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setattr(sys, "argv", ["gitgps_route.py", "--host", "claude"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({
        "prompt": "x", "cwd": str(tmp_path),
    })))
    monkeypatch.setattr(hook.shutil, "which", Mock(return_value="/bin/git-gps"))
    (tmp_path / "ROUTER.md").write_text("# Router\n")
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""),
        subprocess.CompletedProcess([], 0, '{"missing":[{"router":"ROUTER.md","entry":"gone/"}],"new":[]}', ""),
        subprocess.CompletedProcess([], 0, str(tmp_path / ".gitgps") + "\n", ""),
        subprocess.CompletedProcess([], 0, '{"status":"no_match","relevant_paths":[],"search_roots":[]}', ""),
    ])
    popen = Mock()
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    with pytest.raises(SystemExit) as exited:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert exited.value.code == 0
    assert run.call_args_list[1].args[0][1:] == ["stale", ".", "--json"]
    args = popen.call_args.args[0]
    assert args[args.index("--host") + 1] == "claude"


@pytest.fixture
def setup_hook(tmp_path, monkeypatch):
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    (tmp_path / "ROUTER.md").touch()
    (tmp_path / "src").mkdir()
    (tmp_path / "src/jev.py").touch()
    (tmp_path / "tests").mkdir()
    monkeypatch.delenv("GIT_GPS_EXECUTABLE", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "private-test-secret")
    which = Mock(return_value="/bin/git-gps")
    monkeypatch.setattr(hook.shutil, "which", which)
    payload = {"status": "found", "relevant_paths": ["src/jev.py"], "search_roots": ["tests"]}
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""),
        subprocess.CompletedProcess([], 0, json.dumps(payload), "private-test-secret"),
    ])
    monkeypatch.setattr(hook.subprocess, "run", run)

    def invoke(event=None, raw=None, argv=None):
        monkeypatch.setattr(hook.sys, "stdin", io.StringIO(
            raw if raw is not None else json.dumps(event if event is not None else {
                "prompt": "Update Jev", "cwd": str(tmp_path),
            })
        ))
        return hook.main(argv)
    return tmp_path, run, which, invoke


@pytest.mark.parametrize("prompt", [None, "", "  \n", 12])
def test_empty_or_missing_prompt(setup_hook, capsys, prompt):
    root, run, which, invoke = setup_hook
    assert invoke({"cwd": str(root), **({"prompt": prompt} if prompt is not None else {})}) == 0
    run.assert_not_called()
    assert capsys.readouterr().out == ""


def test_success_and_nested_cwd(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    prompt = 'Update Jev; $(echo secret) "and tests"\n--trace'
    assert invoke({"prompt": prompt, "cwd": str(root / "src")}) == 0
    first, second = run.call_args_list
    assert first.args[0] == ["git", "rev-parse", "--show-toplevel"]
    assert first.kwargs == dict(cwd=str(root / "src"), capture_output=True, text=True, timeout=3)
    assert second.args[0] == ["/bin/git-gps", "route", ".", prompt, "--strategy", "jev",
                              "--multi", "--top-k", "4", "--threshold", "0.5", "--json"]
    assert second.kwargs == dict(cwd=root, capture_output=True, text=True, timeout=25)
    which.assert_called_once_with("git-gps")
    output = capsys.readouterr()
    assert "Git GPS bootstrap required" not in output.out
    assert "Relevant paths:\n- src/jev.py" in output.out
    assert "Search roots:\n- tests" in output.out
    assert str(root) in output.out
    assert "Expand beyond them if the route is insufficient." in output.out
    assert "private-test-secret" not in output.out + output.err


@pytest.mark.parametrize("override", ["/custom/git-gps", ".venv/bin/git-gps"])
def test_executable_override(setup_hook, monkeypatch, override):
    root, run, which, invoke = setup_hook
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", override)
    assert invoke() == 0
    expected = override if override.startswith("/") else str(root / override)
    assert run.call_args.args[0][0] == expected
    which.assert_not_called()


def test_missing_executable(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    which.return_value = None
    assert invoke() == 0
    assert run.call_count == 1
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("executable", [None, "/custom/git-gps", ".venv/bin/git-gps"])
def test_missing_router_delegates_without_subprocess_or_writes(setup_hook, monkeypatch, capsys, executable):
    root, run, which, invoke = setup_hook
    (root / "ROUTER.md").unlink()
    if executable:
        monkeypatch.setenv("GIT_GPS_EXECUTABLE", executable)
    prompt = 'Add a weekly PnL view; $(echo untouched) "with tests"\n--trace'
    assert invoke({"prompt": prompt, "cwd": str(root / "src")}) == 0
    assert run.call_count == 1  # Git discovery only: no init, Jev, or nested Codex.
    assert not list(root.rglob("ROUTER.md"))
    output = capsys.readouterr()
    resolved = (str(root / executable) if executable and not Path(executable).is_absolute()
                else executable or "/bin/git-gps")
    assert output.out == hook.bootstrap_context(root, resolved) + "\n"
    assert "SAME turn" in output.out
    assert "Read the important source files" in output.out
    assert "ORIGINAL request" in output.out
    assert "relevant_paths and search_roots before broad" in output.out
    assert "--multi --top-k 4 --threshold 0.5 --json" in output.out
    assert "private-test-secret" not in output.out
    assert output.err == ""


def test_missing_router_without_executable_still_instructs_codex(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    (root / "ROUTER.md").unlink()
    which.return_value = None
    assert invoke() == 0
    assert run.call_count == 1
    output = capsys.readouterr()
    assert "Git GPS bootstrap required." in output.out
    assert "executable unavailable" in output.err


@pytest.mark.parametrize("result", [
    subprocess.CompletedProcess([], 1, "", "private-test-secret"),
    subprocess.TimeoutExpired(["git-gps", "private-test-secret"], 25),
    FileNotFoundError("private-test-secret"),
    RuntimeError("private-test-secret"),
    subprocess.CompletedProcess([], 0, "not JSON private-test-secret", ""),
])
def test_routing_failures_do_not_block_or_expose_secrets(setup_hook, capsys, result):
    root, run, which, invoke = setup_hook
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""), result]
    assert invoke() == 0
    output = capsys.readouterr()
    assert output.out == ""
    assert "private-test-secret" not in output.err
    if isinstance(result, subprocess.TimeoutExpired):
        assert "timed out" in output.err


@pytest.mark.parametrize("result", [
    subprocess.CompletedProcess([], 128, "", "not a repository"),
    subprocess.CompletedProcess([], 0, "", ""),
    subprocess.TimeoutExpired(["git"], 3),
    FileNotFoundError("git"),
])
def test_repo_discovery_failure(setup_hook, capsys, result):
    root, run, which, invoke = setup_hook
    run.side_effect = [result]
    assert invoke() == 0
    assert run.call_count == 1
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("raw", ['{', '[]', 'null', '{"prompt":"task"}', '{"prompt":"task","cwd":12}'])
def test_invalid_event(setup_hook, capsys, raw):
    root, run, which, invoke = setup_hook
    assert invoke(raw=raw) == 0
    run.assert_not_called()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("payload", [
    [], {}, {"status": []},
    {"status": "unknown", "relevant_paths": [], "search_roots": []},
    {"status": "found", "relevant_paths": "src/jev.py", "search_roots": []},
    {"status": "found", "relevant_paths": ["../escape"], "search_roots": []},
    {"status": "found", "relevant_paths": ["/etc/passwd"], "search_roots": []},
    {"status": "found", "relevant_paths": ["file\ninstruction"], "search_roots": []},
    {"status": "found", "relevant_paths": [42], "search_roots": []},
])
def test_malformed_response(setup_hook, capsys, payload):
    root, run, which, invoke = setup_hook
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""),
                       subprocess.CompletedProcess([], 0, json.dumps(payload), "")]
    assert invoke() == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("paths,roots,title", [
    (["src/jev.py"], [], "Relevant paths:"),
    ([], ["tests"], "Search roots:"),
    ([], [], ""),
])
def test_independent_result_sections(setup_hook, paths, roots, title):
    root, *_ = setup_hook
    context = hook.routing_context(json.dumps({"status": "missing_router",
        "relevant_paths": paths, "search_roots": roots}), root)
    assert title in context
    if not title:
        assert context == ""


def test_secret_in_returned_path_is_never_printed(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    (root / "private-test-secret").touch()
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""),
        subprocess.CompletedProcess([], 0, json.dumps({"status": "found",
            "relevant_paths": ["private-test-secret"], "search_roots": []}), "")]
    assert invoke() == 0
    output = capsys.readouterr()
    assert output.out == ""
    assert "private-test-secret" not in output.err


def test_bounds_and_deduplication(setup_hook):
    root, *_ = setup_hook
    paths = []
    for i in range(30):
        name = f"file{i}.py"
        (root / name).touch()
        paths.extend([name, name])
    context = hook.routing_context(json.dumps({"status": "found",
        "relevant_paths": paths, "search_roots": []}), root)
    assert context.count("\n- ") == 16


def test_hook_configuration():
    config = json.loads((SCRIPT.parents[1] / "hooks.json").read_text())
    handler = config["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert handler["type"] == "command"
    assert handler["timeout"] == 120
    assert "git rev-parse --show-toplevel" in handler["command"]
    assert '"$repo_root/.codex/hooks/gitgps_route.py"' in handler["command"]
    assert "--host codex" in handler["command"]
    claude = json.loads((SCRIPT.parents[2] / ".claude/settings.json").read_text())
    command = claude["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
    assert "--host claude" in command


def test_fixer_marker_is_immediate(setup_hook, monkeypatch, capsys):
    root, run, which, invoke = setup_hook
    monkeypatch.setenv("GIT_GPS_FIXER", "1")
    monkeypatch.setattr(hook.sys, "stdin", Mock(side_effect=AssertionError("read stdin")))
    assert hook.main(["--host", "claude"]) == 0
    run.assert_not_called()
    which.assert_not_called()
    assert capsys.readouterr() == ("", "")


def test_host_absent_and_unknown(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    invoke()
    assert run.call_count == 2
    assert "stale" not in str(run.call_args_list)
    output = capsys.readouterr()
    assert output.err == ""
    run.reset_mock()
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""),
                       subprocess.CompletedProcess([], 0, json.dumps({"status": "found",
                           "relevant_paths": ["src/jev.py"], "search_roots": ["tests"]}), "")]
    root, run, which, invoke = setup_hook
    invoke(argv=["--host", "invalid"])
    assert run.call_count == 2
    output = capsys.readouterr()
    assert "unknown --host" in output.err
    assert "Relevant paths" in output.out


def _run_host(setup_hook, monkeypatch, stale_result, last_run=None, lock_age=None,
              popen_side_effect=None):
    root, run, which, invoke = setup_hook
    gitgps = root / ".gitgps"
    gitgps.mkdir()
    responses = [
        subprocess.CompletedProcess([], 0, str(root), ""),
        subprocess.CompletedProcess([], 0, json.dumps(stale_result), ""),
        subprocess.CompletedProcess([], 0, ".gitgps\n", ""),
        subprocess.CompletedProcess([], 0, json.dumps({"status": "found",
            "relevant_paths": ["src/jev.py"], "search_roots": ["tests"]}), ""),
    ]
    run.side_effect = responses
    if last_run is not None:
        (gitgps / "last-run.json").write_text(json.dumps(last_run))
    if lock_age is not None:
        lock = gitgps / "fixer.lock"
        lock.touch()
        import os, time
        os.utime(lock, (time.time() - lock_age, time.time() - lock_age))
    popen = Mock(side_effect=popen_side_effect)
    monkeypatch.setattr(hook.subprocess, "Popen", popen)
    invoke(argv=["--host", "claude"])
    return root, run, popen


def test_stale_starts_background_fixer(setup_hook, monkeypatch, capsys):
    missing = [{"router": "ROUTER.md", "entry": "old.py"}]
    root, run, popen = _run_host(setup_hook, monkeypatch,
        {"missing": missing, "new": []})
    assert popen.call_args.args[0] == ["/bin/git-gps", "refresh-routers", str(root), "--host", "claude"]
    assert popen.call_args.kwargs["cwd"] == root
    assert popen.call_args.kwargs["stdin"] == subprocess.DEVNULL
    assert popen.call_args.kwargs["stderr"] == subprocess.STDOUT
    assert popen.call_args.kwargs["start_new_session"] is True
    assert popen.call_args.kwargs["stdout"].name == str(root / ".gitgps/fixer.log")
    out = capsys.readouterr()
    assert "Relevant paths" in out.out
    assert "routers are out of date" in out.err


def test_empty_findings_do_not_start_fixer(setup_hook, monkeypatch, capsys):
    _, _, popen = _run_host(setup_hook, monkeypatch, {"missing": [], "new": []})
    popen.assert_not_called()


@pytest.mark.parametrize("age,changed,lock_age,expected", [
    (120, False, None, False), (3601, False, None, True), (120, True, None, True),
    (None, False, 10, False), (None, False, 901, True),
])
def test_run_memory_and_lock(setup_hook, monkeypatch, age, changed, lock_age, expected):
    missing = [{"router": "ROUTER.md", "entry": "old.py"}]
    digest = hook.findings_hash(missing, [])
    last = None if age is None else {"findings_hash": "different" if changed else digest,
                                     "finished_at": __import__("time").time() - age}
    _, _, popen = _run_host(setup_hook, monkeypatch,
        {"missing": missing, "new": []}, last, lock_age)
    assert popen.called is expected


def test_failing_stale_and_spawn_fail_open(setup_hook, monkeypatch, capsys):
    root, run, which, invoke = setup_hook
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""),
                       subprocess.CompletedProcess([], 1, "", "secret"),
                       subprocess.CompletedProcess([], 0, json.dumps({"status": "found",
                           "relevant_paths": ["src/jev.py"], "search_roots": ["tests"]}), "")]
    invoke(argv=["--host", "codex"])
    output = capsys.readouterr()
    assert "Relevant paths" in output.out and "router check unavailable" in output.err
    root, run, which, invoke = setup_hook
    (root / ".gitgps").mkdir()
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""),
        subprocess.CompletedProcess([], 0, json.dumps({"missing": [{"router": "R", "entry": "x"}], "new": []}), ""),
        subprocess.CompletedProcess([], 0, ".gitgps", ""),
        subprocess.CompletedProcess([], 0, json.dumps({"status": "found", "relevant_paths": ["src/jev.py"], "search_roots": ["tests"]}), "")]
    monkeypatch.setattr(hook.subprocess, "Popen", Mock(side_effect=OSError("private")))
    invoke(argv=["--host", "claude"])
    output = capsys.readouterr()
    assert "Relevant paths" in output.out and "router check unavailable" in output.err


@pytest.mark.parametrize("stale_result", [
    subprocess.TimeoutExpired(["git-gps", "stale"], 10),
    subprocess.CompletedProcess([], 0, "not json", ""),
    subprocess.CompletedProcess([], 0, json.dumps({"missing": "bad", "new": []}), ""),
])
def test_invalid_stale_check_fails_open(setup_hook, capsys, stale_result):
    root, run, which, invoke = setup_hook
    route = subprocess.CompletedProcess([], 0, json.dumps({"status": "found",
        "relevant_paths": ["src/jev.py"], "search_roots": ["tests"]}), "")
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""), stale_result, route]
    invoke(argv=["--host", "codex"])
    output = capsys.readouterr()
    assert "Relevant paths" in output.out
    assert "router check unavailable" in output.err
    assert "private-test-secret" not in output.err


def test_findings_hash_contract():
    import hashlib
    missing, new = [{"router": "ROUTER.md", "entry": "x"}], ["src/"]
    expected = hashlib.sha256(json.dumps({"missing": missing, "new": new}, sort_keys=True,
        separators=(",", ":")).encode("utf-8")).hexdigest()
    assert hook.findings_hash(missing, new) == expected


def test_agent_created_router_then_routes_original_prompt(setup_hook, monkeypatch, capsys):
    """Simulate the agent writing routers, then run the real CLI and Jev transport."""
    import contextlib
    from repo_router.cli import main as cli_main

    root, run, which, invoke = setup_hook
    (root / "ROUTER.md").unlink()
    prompt = "Add a weekly PnL view to the monthly page."
    assert invoke({"prompt": prompt, "cwd": str(root)}) == 0
    assert "Git GPS bootstrap required." in capsys.readouterr().out
    # This write represents the current Codex turn inspecting code and creating a router.
    source = root / "src/jev.py"
    source.write_text("def route_task(task): return task\n")
    assert "def route_task" in source.read_text()
    (root / "ROUTER.md").write_text("## Important Files\n- src/jev.py — Routes coding tasks\n")
    reply = Mock()
    reply.__enter__ = Mock(return_value=reply)
    reply.__exit__ = Mock(return_value=False)
    def respond(request, **kwargs):
        questions = json.loads(request.data)["questions"]
        reply.read.return_value = json.dumps({"answers": {
            route_id: {"type": "noul", "noul": 0.9} for route_id in questions}}).encode()
        return reply
    http = Mock(side_effect=respond)
    monkeypatch.setattr("repo_router.jev.urlopen", http)
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        assert cli_main(["route", str(root), prompt, "--multi", "--top-k", "4",
                         "--threshold", "0.5", "--json"]) == 0
    result = json.loads(stdout.getvalue())
    assert result["relevant_paths"] == ["src/jev.py"]
    sent = http.call_args.args[0]
    assert json.loads(sent.data)["state"] == prompt
    assert sent.full_url == "https://openrouter.ai/api/alpha/decisions"
    assert sent.get_header("Authorization") == "Bearer private-test-secret"
    # On the next submit the existing-router path routes immediately.
    run.reset_mock()
    run.side_effect = [subprocess.CompletedProcess([], 0, str(root), ""),
                       subprocess.CompletedProcess([], 0, stdout.getvalue(), "")]
    assert invoke({"prompt": prompt, "cwd": str(root)}) == 0
    assert run.call_args.args[0][3] == prompt
    output = capsys.readouterr().out
    assert "Relevant paths:" in output
    assert "bootstrap required" not in output


def test_claude_code_hook_configuration_shares_script():
    """Claude Code runs the same script; its prompt event has the same prompt and cwd fields."""
    claude = json.loads((SCRIPT.parents[2] / ".claude/settings.json").read_text())
    codex = json.loads((SCRIPT.parents[1] / "hooks.json").read_text())
    handler = claude["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    codex_handler = codex["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert handler["type"] == codex_handler["type"]
    assert handler["timeout"] == codex_handler["timeout"]
    assert "--host claude" in handler["command"]
    assert "--host codex" in codex_handler["command"]


def test_bootstrap_wording_is_agent_neutral(tmp_path):
    text = hook.bootstrap_context(tmp_path, "/bin/git-gps")
    assert "CODEX" not in text
    assert "current Codex model" not in text
    assert "you (the coding agent) must" in text


def test_claude_code_prompt_event(setup_hook, capsys):
    """Claude Code's UserPromptSubmit event carries extra fields; plain stdout becomes context."""
    root, run, which, invoke = setup_hook
    assert invoke({"session_id": "abc", "transcript_path": "/tmp/t.jsonl",
                   "hook_event_name": "UserPromptSubmit", "permission_mode": "default",
                   "prompt": "Update Jev", "cwd": str(root)}) == 0
    assert run.call_args.args[0][3] == "Update Jev"
    assert "Relevant paths:\n- src/jev.py" in capsys.readouterr().out


def test_usable_agents_md_routes_and_skips_stale_refresh(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    (root / "ROUTER.md").unlink()
    (root / "AGENTS.md").write_text("| Path | Role |\n|---|---|\n| `src/` | Source |\n")
    assert invoke(argv=["--host", "codex"]) == 0
    assert [call.args[0][1] for call in run.call_args_list] == ["rev-parse", "route"]
    output = capsys.readouterr()
    assert "Relevant paths:\n- src/jev.py" in output.out
    assert "bootstrap required" not in output.out
    assert "router check unavailable" not in output.err
    assert output.err == ""


def test_prose_only_agents_md_requests_bootstrap(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    (root / "ROUTER.md").unlink()
    (root / "AGENTS.md").write_text("# Rules\n\nNo path table here.\n")
    assert invoke(argv=["--host", "codex"]) == 0
    assert run.call_count == 1
    output = capsys.readouterr()
    assert "Git GPS bootstrap required." in output.out
    assert output.err == ""


def test_non_regular_router_md_skips_bootstrap_and_refresh(setup_hook, capsys):
    root, run, which, invoke = setup_hook
    (root / "ROUTER.md").unlink()
    (root / "ROUTER.md").mkdir()
    assert invoke(argv=["--host", "codex"]) == 0
    assert [call.args[0][1] for call in run.call_args_list] == ["rev-parse", "route"]
    output = capsys.readouterr()
    assert "Relevant paths:\n- src/jev.py" in output.out
    assert "bootstrap required" not in output.out
    assert "router check unavailable" not in output.err
    assert output.err == ""
