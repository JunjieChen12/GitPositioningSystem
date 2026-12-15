"""Background runner for repairing stale repository routers."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from repo_router import bootstrap, staleness

CODEX_FIXER_MODEL = "gpt-6-luna"
CLAUDE_FIXER_MODEL = "haiku"
FIXER_TIMEOUT = 600
LOCK_MAX_AGE = 900


def fixer_model(host: str) -> str:
    override = os.environ.get("GIT_GPS_FIXER_MODEL")
    if override:
        return override
    return CLAUDE_FIXER_MODEL if host == "claude" else CODEX_FIXER_MODEL


def build_command(host: str, model: str, prompt: str) -> list[str]:
    program = "claude" if host == "claude" else "codex"
    resolved = shutil.which(program)
    if resolved is None:
        raise FileNotFoundError(program)
    if host == "claude":
        return [resolved, "-p", prompt, "--model", model, "--permission-mode", "dontAsk",
                "--tools", "Read,Glob,Grep,Edit,Write", "--allowedTools",
                "Read,Glob,Grep,Edit(ROUTER.md),Write(ROUTER.md),Edit(**/ROUTER.md),Write(**/ROUTER.md)"]
    return [resolved, "exec", "-m", model, "--sandbox", "workspace-write", prompt]


def build_prompt(findings: dict) -> str:
    lines = ["Git GPS found these router problems:"]
    lines.extend(f"- {item['entry']} (listed in {item['router']})" for item in findings["missing"])
    lines.extend(f"- {path} (new)" for path in findings["new"])
    return "\n".join(lines) + """

Fix only these problems, by editing only files named ROUTER.md:
- For each missing entry: remove it, or correct its path if the thing was renamed or moved.
- For each new path: read it; add an entry only if it is a significant folder or file. Leaving it out is fine.
- Do not change, reword or reorder any other existing entry, the Purpose text or anything else in a router. Make the smallest edit that fixes the problems listed.
- Add a nested ROUTER.md only for a major new directory, and then list that directory in its parent router.
- Never read or summarize secrets (.env files, private keys, credentials, tokens) and never put secrets in a router.
- Do nothing else: no other files, no commands that change anything, no commits.

Entry format, one per line under "## Directories" or "## Important Files", path relative to the router's own directory:
## Directories
- static/ — browser-side calendar rendering, note interactions, and API requests

## Important Files
- models.py — persistent application data models
Write each description from what the code actually does; never copy these example descriptions.
"""


def _atomic_json(path: Path, value: object) -> None:
    import tempfile

    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _take_lock(path: Path) -> int | None:
    for attempt in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.write(fd, f"{os.getpid()} {time.time()}".encode("utf-8"))
            return fd
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > LOCK_MAX_AGE and attempt == 0:
                    path.unlink()
                    continue
            except FileNotFoundError:
                continue
            return None
    return None


def refresh_routers(repository: str, host: str) -> int:
    root = bootstrap.find_repository_root(repository)
    directory = staleness.gitgps_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / "fixer.lock"
    fd = _take_lock(lock)
    if fd is None:
        return 0
    os.close(fd)
    try:
        candidates = staleness.candidate_paths(root)
        findings = staleness.check_staleness(root)
        last_run = directory / "last-run.json"
        if not findings["missing"] and not findings["new"]:
            _atomic_json(last_run, {"findings_hash": staleness.findings_hash(findings),
                                    "finished_at": time.time(), "exit_status": 0})
            return 0
        try:
            command = build_command(host, fixer_model(host), build_prompt(findings))
        except FileNotFoundError:
            print(f"git-gps: {host} CLI not found; routers not refreshed.", file=sys.stderr)
            status = 127
        else:
            try:
                result = subprocess.run(command, cwd=root, env={**os.environ, "GIT_GPS_FIXER": "1"},
                                        stdin=subprocess.DEVNULL, timeout=FIXER_TIMEOUT)
                status = result.returncode
            except subprocess.TimeoutExpired:
                status = 124
            except OSError:
                status = 126
        if status == 0:
            staleness.write_snapshot(root, candidates)
        try:
            remaining = staleness.check_staleness(root)
            remaining_hash = staleness.findings_hash(remaining)
        except Exception:
            remaining_hash = staleness.findings_hash(findings)
        _atomic_json(last_run, {"findings_hash": remaining_hash, "finished_at": time.time(),
                                "exit_status": status})
        return status
    finally:
        try:
            lock.unlink()
        except FileNotFoundError:
            pass
