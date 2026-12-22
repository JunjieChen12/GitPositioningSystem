import io
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock
import contextlib

import pytest

from repo_router import hook
from repo_router.cli import main

SCRIPT = Path(__file__).resolve().parents[1] / ".codex/hooks/gitgps_route.py"


@pytest.mark.parametrize("prompt,expected", [
    ("[wc:role] Role: worker\nRead prompt\n\nDo the work", "Do the work"),
    ("[wc:assistant] do it", "do it"),
    ("[wc:project-lead] do it", "do it"),
    ("task\n[wc:follow-through]\nnotes", "task"),
    ("task\n[wc:style]\nstyle notes", "task\n[wc:style]\nstyle notes"),
    ("task\n\n[wc:style]\nstyle notes", "task"),
    ("[wc:style]\nstyle notes", ""),
    ("Brief intro\n[wc:style]\nquoted style marker\n\nMore brief", "Brief intro\n[wc:style]\nquoted style marker\n\nMore brief"),
    (" \n ", ""),
    ('\n\n<pasted_content id="c2b0">\n[card 1] picked: x\n</pasted_content id="c2b0">\n', "[card 1] picked: x"),
    ('<pasted_content id="a">\n[wc:role] Role: worker\n\nDo it\n\n[wc:style]\nx\n</pasted_content id="a">', "Do it"),
])
def test_prompt_normalisation(prompt, expected):
    assert hook._normalise_prompt(prompt) == expected


def test_role_header_without_blank_line_leaves_nothing_to_route(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "[wc:role] Role: worker\nTask body without separator", "cwd": str(tmp_path),
    })))
    run = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    run.assert_not_called()
    assert capsys.readouterr().out == ""


def test_role_header_with_internal_prefix_is_skipped(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "[wc:role] Role: worker\n\n[wc:aside control]\ninternal task",
        "cwd": str(tmp_path),
    })))
    run = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    run.assert_not_called()
    assert capsys.readouterr().out == ""


def test_normalised_task_is_sent_to_route(tmp_path, monkeypatch, capsys):
    (tmp_path / "ROUTER.md").write_text("# Router\n")
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    prompt = "[wc:role] Role: worker\nRead prompt\n\nNormalised task\n\n[wc:style]\nstyle notes"
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": prompt, "cwd": str(tmp_path),
    })))
    route_data = {"status": "found", "relevant_paths": [], "search_roots": []}
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""),
        subprocess.CompletedProcess([], 0, json.dumps(route_data), ""),
    ])
    popen = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    monkeypatch.setattr(hook.subprocess, "Popen", popen)
    assert hook.main(["--host", "claude"]) == 0
    assert run.call_args_list[-1].args[0][3] == "Normalised task"
    assert not any(call.args[0][1] == "stale" for call in run.call_args_list[1:])
    popen.assert_not_called()
    assert capsys.readouterr().out == ""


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
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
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


def _hook_route_result(root):
    return subprocess.CompletedProcess([], 0, json.dumps({
        "status": "found", "relevant_paths": ["src/jev.py"], "search_roots": ["tests"],
    }), "")


def test_wrapper_and_cli_hook_have_matching_output_and_route_argv(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "ROUTER.md").write_text("# Router\n")
    (repo / "src/jev.py").touch()
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")

    wrapper_spec = importlib.util.spec_from_file_location("copied_gitgps_wrapper", SCRIPT)
    wrapper = importlib.util.module_from_spec(wrapper_spec)
    wrapper_spec.loader.exec_module(wrapper)

    def invoke(call):
        run = Mock(side_effect=[
            subprocess.CompletedProcess([], 0, str(repo) + "\n", ""),
            subprocess.CompletedProcess([], 0, json.dumps({"missing": [], "new": []}), ""),
            _hook_route_result(repo),
        ])
        monkeypatch.setattr(hook.subprocess, "run", run)
        monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
            "prompt": "Update the routing tests", "cwd": str(repo),
        })))
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            assert call() == 0
        route_argv = next(args[0] for args, _ in run.call_args_list if args[0][1] == "route")
        return stdout.getvalue(), route_argv

    wrapper_result = invoke(lambda: wrapper.main(["--host", "claude"]))
    cli_result = invoke(lambda: main(["hook", "--host", "claude"]))
    assert wrapper_result == cli_result


def test_wrapper_fallback_runs_executable_with_event_and_fails_open(tmp_path):
    wrapper_dir = tmp_path / "copied"
    wrapper_dir.mkdir()
    copied_wrapper = wrapper_dir / "gitgps_route.py"
    shutil.copyfile(SCRIPT, copied_wrapper)
    fake_path = tmp_path / "fake-bin"
    fake_path.mkdir()
    fake_executable = tmp_path / "fake-git-gps"
    capture = tmp_path / "captured.txt"
    fake_executable.write_text(
        "#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$CAPTURE_PATH\"\n"
        "printf '%s\\n' '--stdin--' >> \"$CAPTURE_PATH\"\n"
        "/bin/cat >> \"$CAPTURE_PATH\"\nprintf 'ROUTED\\n'\n"
    )
    fake_executable.chmod(0o755)
    event = '{"prompt":"fallback task","cwd":"/tmp/example"}'
    env = {
        "HOME": str(tmp_path / "home"),
        "PATH": str(fake_path),
        "GIT_GPS_EXECUTABLE": str(fake_executable),
        "CAPTURE_PATH": str(capture),
        "WHEELCHAIR_SESSION_TOKEN": "",
    }
    result = subprocess.run(
        [sys.executable, "-S", "-I", str(copied_wrapper), "--host", "claude"],
        input=event, capture_output=True, text=True, env=env, timeout=30,
    )
    assert result.returncode == 0
    assert result.stdout == "ROUTED\n"
    args_text, stdin_text = capture.read_text().split("--stdin--\n", 1)
    assert args_text == "hook\n--host\nclaude\n"
    assert stdin_text == event

    no_executable_env = {
        "HOME": str(tmp_path / "home-without-executable"),
        "PATH": str(fake_path),
        "WHEELCHAIR_SESSION_TOKEN": "",
    }
    missing = subprocess.run(
        [sys.executable, "-S", "-I", str(copied_wrapper), "--host", "claude"],
        input=event, capture_output=True, text=True, env=no_executable_env, timeout=30,
    )
    assert missing.returncode == 0
    assert missing.stdout == ""
    assert len(missing.stderr.splitlines()) == 1


@pytest.mark.parametrize("user_present", [False, True])
@pytest.mark.parametrize("repo_registered", [False, True])
@pytest.mark.parametrize("inside_wheelchair", [False, True])
@pytest.mark.parametrize("scope_user", [False, True])
def test_s5_registration_matrix(tmp_path, monkeypatch, capsys, user_present,
                                repo_registered, inside_wheelchair, scope_user):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    use_config_override = (int(user_present) + int(repo_registered) +
                           int(inside_wheelchair) + int(scope_user)) % 2 == 0
    if use_config_override:
        user_config_dir = tmp_path / "separate-claude-config"
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(user_config_dir))
    else:
        user_config_dir = home / ".claude"
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    user_config = user_config_dir / "settings.json"
    if user_present:
        _write_config(user_config, '"/opt/git-gps" hook --host claude --scope user')

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ROUTER.md").write_text("# Router\n")
    if repo_registered:
        _write_config(repo / ".claude/settings.json", ".codex/hooks/gitgps_route.py --host claude")
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    if inside_wheelchair:
        monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    else:
        monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "ordinary task", "cwd": str(repo),
    })))

    def mocked_run(argv, **kwargs):
        if argv == ["git", "rev-parse", "--show-toplevel"]:
            return subprocess.CompletedProcess(argv, 0, str(repo) + "\n", "")
        if argv[1] == "stale":
            return subprocess.CompletedProcess(argv, 0, json.dumps({"missing": [], "new": []}), "")
        if argv[1] == "route":
            return _hook_route_result(repo)
        raise AssertionError(f"unexpected subprocess: {argv}")

    run = Mock(side_effect=mocked_run)
    popen = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    monkeypatch.setattr(hook.subprocess, "Popen", popen)
    argv = ["--host", "claude"] + (["--scope", "user"] if scope_user else [])
    assert hook.main(argv) == 0

    should_route = scope_user or not user_present
    should_check_stale = ((not inside_wheelchair and repo_registered) if scope_user
                          else (not inside_wheelchair and not user_present))
    route_calls = [call for call in run.call_args_list if call.args[0][1] == "route"]
    stale_calls = [call for call in run.call_args_list if call.args[0][1] == "stale"]
    assert bool(route_calls) is should_route
    assert bool(stale_calls) is should_check_stale
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == ""
    popen.assert_not_called()


def test_outside_wheelchair_repo_hook_preserves_raw_internal_looking_prompt(
        tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ROUTER.md").write_text("# Router\n")
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    raw_prompt = "[wc:aside control] keep the complete raw user prompt"
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": raw_prompt, "cwd": str(repo),
    })))
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, str(repo) + "\n", ""),
        subprocess.CompletedProcess([], 0, json.dumps({"missing": [], "new": []}), ""),
        subprocess.CompletedProcess([], 0, json.dumps({
            "status": "no_match", "relevant_paths": [], "search_roots": [],
        }), ""),
    ])
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    assert run.call_args_list[-1].args[0][3] == raw_prompt
    assert any(call.args[0][1] == "stale" for call in run.call_args_list)


@pytest.mark.parametrize("failure", [RuntimeError("home unavailable"), KeyError("HOME")])
def test_home_lookup_failure_does_not_block_repo_hook(tmp_path, monkeypatch, failure):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ROUTER.md").write_text("# Router\n")
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    monkeypatch.setattr(Path, "home", Mock(side_effect=failure))
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "ordinary task", "cwd": str(repo),
    })))
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, str(repo) + "\n", ""),
        subprocess.CompletedProcess([], 0, json.dumps({"missing": [], "new": []}), ""),
        subprocess.CompletedProcess([], 0, json.dumps({
            "status": "no_match", "relevant_paths": [], "search_roots": [],
        }), ""),
    ])
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    assert any(call.args[0][1] == "route" for call in run.call_args_list)


@pytest.mark.parametrize("prompt", [
    "create or update the routers", "Update routers.", "Please refresh the routers",
    "set up routers for this project", "setup the Git GPS routers", "update ROUTER.md",
    "create and update the router", "Can you create/update the router files?",
    "create, update or refresh all the ROUTER.md files in this repo", "update the git-gps router",
    "update router", "create router", "update the router", "Fix the login bug. Then update the routers",
    "Fix login\n- update routers too\n- add tests", "1. Fix login\r\n2. Create router\r\n",
    "Also, please update the routers. " + "Implement the Spec. " * 20,
    "Is login broken? Please also update the routers as well!",
])
def test_router_request_matches(prompt):
    assert hook.is_router_request(prompt)


@pytest.mark.parametrize("prompt", [
    "create a router for users", "set up the network routers",
    "update the Express routers", "create the routers for users and orders",
    "don't update the routers", "how do I update the routers?", "update the router configuration",
    "Fix login. Don't update the routers.", "Fix login. How do I update the routers?",
    "Fix login. Never create routers", "Fix login and update the routers", "> update the routers",
    "Check that the hook can update the routers. Then stop",
    "what are routers", "",
])
def test_router_request_ignores_other_work(prompt):
    assert not hook.is_router_request(prompt)


@pytest.mark.parametrize("inside", [True, False])
@pytest.mark.parametrize("has_router", [True, False])
def test_router_request_injects_instructions_without_key_or_routing(
        tmp_path, monkeypatch, capsys, inside, has_router):
    if has_router:
        (tmp_path / "ROUTER.md").write_text("# Router\n")
    prompt = "create or update the routers"
    if inside:
        monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
        prompt = ('\n\n<pasted_content id="c2b0">\n' + prompt +
                  '\n\n[wc:follow-through]\nref: x\n</pasted_content id="c2b0">\n')
    else:
        monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({"prompt": prompt, "cwd": str(tmp_path)})))
    run = Mock(return_value=subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""))
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main([]) == 0
    assert run.call_count == 1  # Git discovery only.
    output = capsys.readouterr().out
    assert output == hook.router_request_context(tmp_path) + "\n"
    assert "must update the affected ROUTER.md in the same pull request." in output


@pytest.mark.parametrize("inside,prefix,suffix,expected", [
    (True, "", "\n\n[wc:follow-through]\nref: x", True),
    (True, "[wc:assistant] ", "\n\n[wc:follow-through]\nref: x", True),
    (True, "", "", False),
    (True, "[wc:role] Role: worker\n\n", "", False),
    (True, "[wc:from wc-1-lead] ", "\n\n[wc:follow-through]\nref: x", False),
    (True, "[card 1] answered: ", "\n\n[wc:follow-through]\nref: x", False),
    (False, "", "", True),
])
def test_longer_message_triggers_only_when_from_user(
        tmp_path, monkeypatch, capsys, inside, prefix, suffix, expected):
    if inside:
        monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    else:
        monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    prompt = (f'\n\n<pasted_content id="1">\n{prefix}Fix the login bug.\nUpdate the routers.'
              f'{suffix}\n</pasted_content id="1">\n')
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({"prompt": prompt, "cwd": str(tmp_path)})))
    run = Mock(return_value=subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""))
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main([]) == 0
    output = capsys.readouterr().out
    assert ("Git GPS router request." in output) is expected
    if expected:
        assert "Do everything else the message asks for as well." in output


@pytest.mark.parametrize("marker", ["[wc:from wc-1-lead]", "[wc:context stub]", "[card 1] answered:"])
def test_wrapped_internal_messages_never_trigger_router_request(tmp_path, monkeypatch, capsys, marker):
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    prompt = f'\n\n<pasted_content id="1">\n{marker} update the routers\n</pasted_content id="1">\n'
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({"prompt": prompt, "cwd": str(tmp_path)})))
    run = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main([]) == 0
    run.assert_not_called()
    assert capsys.readouterr().out == ""


_LEGACY_ROUTER_REQUEST_TEMPLATE = (
    'Git GPS router request.\n\n'
    'The user\'s message asks you to create or update this repository\'s Git GPS routers\n'
    '(ROUTER.md files). Do everything else the message asks for as well. Ignore these\n'
    'instructions if the message clearly means another kind of router (such as a web or\n'
    'network router), only quotes the request, or says not to do it. If your role is\n'
    'read-only (such as a reviewer or verifier), write nothing and ignore these\n'
    'instructions. Otherwise follow your usual rules for approval, then:\n'
    '1. Inspect the repository structure using your existing repository tools.\n'
    '2. Read the important source files necessary to understand each major directory.\n'
    '3. Create a root ROUTER.md based on actual file contents and responsibilities.\n'
    '4. Create nested ROUTER.md files only where hierarchical routing is useful, such as\n'
    '   src/, tests/, frontend/, or backend/. Do not create one in every tiny directory.\n'
    '   Preserve existing nested routers.\n'
    '5. Keep descriptions concise and functional. Avoid labels like "Python file" or\n'
    '   "source files"; describe the behavior evidenced by the code.\n'
    '6. Respect .gitignore where practical. Do not inspect or summarize obvious secrets\n'
    '   (.env, private keys, credentials, API tokens, or secret files). Exclude generated,\n'
    '   ignored, binary, and secret files from routers. Never put secrets into ROUTER.md.\n'
    '7. Where routers already exist, bring them up to date instead of replacing them: add\n'
    '   missing paths, remove or correct entries whose path moved or is gone, and fix\n'
    '   descriptions that no longer match the files. Keep entries that are still right.\n'
    '8. Add this rule to the repository\'s contributing guide, unless it is already there:\n'
    '   "Any change that adds, moves, renames or deletes files, or changes what a file is for, must update the affected ROUTER.md in the same pull request."\n'
    '   That is the first that exists of CONTRIBUTING.md, .github/CONTRIBUTING.md and\n'
    '   docs/CONTRIBUTING.md; create a root CONTRIBUTING.md if there is none. If your\n'
    '   starting instructions name a different repo law file, add the rule there as well.\n'
    '9. In a wheelchair thread, deliver this as the thread\'s normal pull request. Elsewhere,\n'
    '   leave the changes for the user to review unless they asked you to commit.\n\n'
    'Use this supported format (paths are relative to the containing router):\n\n'
    '# Router\n\n'
    '## Purpose\n'
    'Concise description of this repository/directory.\n\n'
    '## Directories\n'
    '- src/ — production source code and major application logic\n'
    '- tests/ — automated tests\n\n'
    '## Important Files\n'
    '- main.py — FastAPI application startup and note CRUD endpoints\n'
    '- models.py — persistent application data models\n\n'
    'These entries are examples; include only real paths and descriptions verified by\n'
    'reading this repository\'s files. A useful directory description might be:\n'
    '- static/ — browser-side calendar rendering, note interactions, and API requests\n\n'
    'Use your current model and tools. Do not call a general-purpose external\n'
    'model/API, change model configuration, or launch another coding-agent process\n'
    '(such as codex exec or claude -p) recursively.\n\n'
    'Repository root: "/example/repo"'
)


def _write_usable_agents(repo: Path) -> None:
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "app.py").write_text("x = 1\n")
    (repo / "AGENTS.md").write_text("| Path | Role |\n|---|---|\n| `src/` | Source code |\n")


@pytest.mark.parametrize("mode", ["none", "router_md", "prose_agents"])
def test_router_request_context_legacy_byte_for_byte(tmp_path, mode):
    if mode == "router_md":
        (tmp_path / "ROUTER.md").write_text("# Router\n")
    elif mode == "prose_agents":
        (tmp_path / "AGENTS.md").write_text("# Rules\n\nNo tables here.\n")
    expected = _LEGACY_ROUTER_REQUEST_TEMPLATE.replace('"/example/repo"', json.dumps(str(tmp_path)))
    assert hook.router_request_context(tmp_path) == expected


def test_router_request_context_agents_md_variant(tmp_path, monkeypatch, capsys):
    _write_usable_agents(tmp_path)
    text = hook.router_request_context(tmp_path)
    assert "AGENTS.md" in text
    assert "existing headings and table format" in text
    assert "Do not create any ROUTER.md file." in text
    assert "Create a root ROUTER.md" not in text
    assert "CONTRIBUTING" not in text
    assert "contributing guide" not in text.lower()
    assert "# Router" not in text
    assert "read-only" in text
    assert "obvious secrets" in text
    assert "normal pull request" in text
    assert "Use your current model and tools." in text
    assert json.dumps(str(tmp_path)) in text

    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "update the routers", "cwd": str(tmp_path),
    })))
    run = Mock(return_value=subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""))
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main([]) == 0
    assert run.call_count == 1
    assert capsys.readouterr().out == text + "\n"


def test_wheelchair_usable_agents_md_routes_without_refresh_or_bootstrap(tmp_path, monkeypatch, capsys):
    _write_usable_agents(tmp_path)
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "Where is app?", "cwd": str(tmp_path),
    })))
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""),
        _hook_route_result(tmp_path),
    ])
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    assert [call.args[0][1] for call in run.call_args_list] == ["rev-parse", "route"]
    output = capsys.readouterr()
    assert "Git GPS bootstrap required" not in output.out
    assert output.err == ""


def test_outside_wheelchair_usable_agents_md_routes_and_skips_refresh(tmp_path, monkeypatch, capsys):
    _write_usable_agents(tmp_path)
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "Where is app?", "cwd": str(tmp_path),
    })))
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""),
        _hook_route_result(tmp_path),
    ])
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    assert [call.args[0][1] for call in run.call_args_list] == ["rev-parse", "route"]
    output = capsys.readouterr()
    assert "Git GPS bootstrap required" not in output.out
    assert "router check unavailable" not in output.err
    assert output.err == ""


def test_prose_only_agents_md_keeps_today_behaviour(tmp_path, monkeypatch, capsys):
    (tmp_path / "AGENTS.md").write_text("# Rules\n\nJust prose.\n")
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "task", "cwd": str(tmp_path),
    })))
    run = Mock(return_value=subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""))
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "codex"]) == 0
    assert run.call_count == 1
    assert capsys.readouterr().out == ""

    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "task", "cwd": str(tmp_path),
    })))
    assert hook.main(["--host", "codex"]) == 0
    assert "Git GPS bootstrap required." in capsys.readouterr().out


@pytest.mark.parametrize("with_agents", [False, True])
def test_non_regular_router_md_keeps_today_behaviour_and_skips_refresh(
        tmp_path, monkeypatch, capsys, with_agents):
    (tmp_path / "ROUTER.md").mkdir()
    if with_agents:
        _write_usable_agents(tmp_path)
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "task", "cwd": str(tmp_path),
    })))
    run = Mock(return_value=subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""))
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    assert run.call_count == 1
    assert capsys.readouterr().out == ""

    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "task", "cwd": str(tmp_path),
    })))
    run.side_effect = [
        subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""),
        _hook_route_result(tmp_path),
    ]
    assert hook.main(["--host", "claude"]) == 0
    assert [call.args[0][1] for call in run.call_args_list] == ["rev-parse", "rev-parse", "route"]
    output = capsys.readouterr()
    assert "Git GPS bootstrap required" not in output.out
    assert "router check unavailable" not in output.err
    assert output.err == ""


def test_out_of_repo_agents_symlink_not_treated_as_router(tmp_path, tmp_path_factory, monkeypatch, capsys):
    outside = tmp_path_factory.mktemp("outside")
    external = outside / "AGENTS.md"
    external.write_text("| Path | Role |\n|---|---|\n| `src/` | External |\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "AGENTS.md").symlink_to(external)
    monkeypatch.setenv("GIT_GPS_EXECUTABLE", "/bin/git-gps")
    monkeypatch.setenv("WHEELCHAIR_SESSION_TOKEN", "inside")
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "task", "cwd": str(tmp_path),
    })))
    run = Mock(return_value=subprocess.CompletedProcess([], 0, str(tmp_path) + "\n", ""))
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main(["--host", "claude"]) == 0
    assert run.call_count == 1
    assert capsys.readouterr().out == ""

    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps({
        "prompt": "task", "cwd": str(tmp_path),
    })))
    assert hook.main(["--host", "claude"]) == 0
    assert "Git GPS bootstrap required." in capsys.readouterr().out
