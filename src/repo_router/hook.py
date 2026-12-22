"""Inject optional Git GPS starting locations; routing must never block a prompt."""

import json
import hashlib
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import time
import re

from repo_router.router import router_path


STATUSES = {"found", "no_match", "missing_router", "missing_target",
            "max_depth", "cycle", "budget_exceeded"}
MAX_LOCATIONS = 16


def is_gitgps_hook_command(command: str) -> bool:
    return "gitgps_route.py" in command or re.search(r"git-gps[\"']?\s+hook\b", command) is not None


def _hook_commands(data):
    if not isinstance(data, dict):
        return
    groups = data.get("hooks", {}).get("UserPromptSubmit", []) if isinstance(data.get("hooks"), dict) else []
    if not isinstance(groups, list):
        return
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            continue
        for entry in group["hooks"]:
            if isinstance(entry, dict) and entry.get("type") == "command" and isinstance(entry.get("command"), str):
                yield entry["command"]


def _registered(path: Path, user_scope: bool = False) -> bool:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return any(is_gitgps_hook_command(command) and (not user_scope or re.search(r"--scope(?:=|\s+)user\b", command))
                   for command in _hook_commands(data))
    except (OSError, ValueError, TypeError):
        return False


def _user_config(host: str) -> Path:
    if host == "claude":
        return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "hooks.json"


def _repo_config(repo_root: Path, host: str) -> Path:
    return repo_root / (".claude/settings.json" if host == "claude" else ".codex/hooks.json")


# Wheelchair adds this block to the user's own messages, never to agent briefs.
_FOLLOW_THROUGH = re.compile(r"(?m)^\[wc:follow-through\]\s*$")


def _normalise_prompt(prompt: str) -> str:
    # Claude Code wraps terminal pastes, which is how wheelchair delivers messages.
    text = re.sub(r"</?pasted_content\s+id=[^>]*>", "", prompt).lstrip()
    if text.startswith("[wc:role]"):
        split = re.search(r"\r?\n\s*\r?\n", text)
        text = text[split.end():] if split else ""
    for marker in ("[wc:assistant]", "[wc:project-lead]"):
        if text.startswith(marker):
            text = text[len(marker):].lstrip(" \t\r\n")
            break
    follow = _FOLLOW_THROUGH.search(text)
    if follow:
        text = text[:follow.start()]
    style_starts = list(re.finditer(r"(?m)^\[wc:style\]\r?$", text))
    style = style_starts[-1] if style_starts else None
    if style and (style.start() == 0 or text[:style.start()].endswith("\n\n")):
        text = text[:style.start()]
    return text.strip()


_VERB = r"(?:create|update|refresh|set\s?up|make|add)"
_SCOPE = r"(?:this|the|my|our)\s+(?:project|repo|repository|codebase)"
_LEAD_IN = r"(?:(?:and|then|also|next|finally|lastly|after that)\s*,?\s+)*"
# A whole sentence or line must be the request, so other router work does not match.
_ROUTER_REQUEST = re.compile(
    r"(?:[-*•]\s+)?" + _LEAD_IN + r"(?:(?:please|can you|could you)\s+)*" + _LEAD_IN
    + _VERB + r"(?:(?:\s*,\s*|\s*/\s*|\s+)(?:(?:and/or|and|or)\s+)?" + _VERB + r")*"
    + r"\s+(?:(?:all|the|my|our|a|any|" + _SCOPE + r"'s)\s+)*"
    + r"(?:(?:root|nested|missing|existing)\s+)*"
    + r"(?:(?:git[\s-]?gps\s+routers?|(?:git[\s-]?gps\s+)?router\.md|router\s+files?)(?:\s+files?)?|routers?)"
    + r"(?:\s+(?:(?:for|in|of)\s+" + _SCOPE + r"|here|now|please|too|also|as\s+well))*\s*[.!?;]*",
    re.IGNORECASE,
)


def is_router_request(prompt: str, whole: bool = False) -> bool:
    """Whether a sentence or line (or, with whole, the entire prompt) asks for routers."""
    parts = [prompt.strip()]
    if not whole:
        parts += (part.strip() for part in re.split(r"\n|(?<=[.!?;])\s+", prompt))
    return any(len(part) <= 200 and _ROUTER_REQUEST.fullmatch(part) for part in parts)


def routing_context(output: str, repo_root: Path) -> str:
    """Validate the JSON contract and keep only safe repository locations."""
    if len(output) > 65536:
        raise ValueError("oversized response")
    data = json.loads(output)
    if not isinstance(data, dict) or data.get("status") not in STATUSES:
        raise ValueError("invalid status")
    sections = []
    for field, title in (("relevant_paths", "Relevant paths"), ("search_roots", "Search roots")):
        values = data.get(field)
        if not isinstance(values, list):
            raise ValueError("invalid paths")
        locations = []
        for value in values:
            if (not isinstance(value, str) or not value or len(value) > 240
                    or any(ord(char) < 32 or ord(char) == 127 for char in value)):
                raise ValueError("invalid path")
            path = Path(value)
            target = (repo_root / path).resolve()
            if path.is_absolute() or not target.is_relative_to(repo_root):
                raise ValueError("path outside repository")
            if field == "relevant_paths" and not target.is_file():
                continue
            if field == "search_roots" and not target.is_dir():
                continue
            normalized = target.relative_to(repo_root).as_posix()
            if normalized not in locations and len(locations) < MAX_LOCATIONS:
                locations.append(normalized)
        if locations:
            sections.append(title + ":\n" + "\n".join(f"- {path}" for path in locations))
    if not sections:
        return ""
    context = "Git GPS routing context:\n\n" + "\n\n".join(sections) + (
        "\n\nPaths are relative to the repository root: " + str(repo_root) +
        "\nThese are suggested starting locations, not guaranteed edit targets.\n"
        "Start with these Git GPS routed locations. Inspect them before doing a broad "
        "repository search. Expand beyond them if the route is insufficient."
    )
    # Even a malformed executable response must not echo the inherited secret.
    if any(value and value in context for name, value in os.environ.items()
           if any(word in name.upper() for word in ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL"))):
        raise ValueError("unsafe response")
    return context


_ROUTER_STEPS = """1. Inspect the repository structure using your existing repository tools.
2. Read the important source files necessary to understand each major directory.
3. Create a root ROUTER.md based on actual file contents and responsibilities.
4. Create nested ROUTER.md files only where hierarchical routing is useful, such as
   src/, tests/, frontend/, or backend/. Do not create one in every tiny directory.
   Preserve existing nested routers.
5. Keep descriptions concise and functional. Avoid labels like "Python file" or
   "source files"; describe the behavior evidenced by the code.
6. Respect .gitignore where practical. Do not inspect or summarize obvious secrets
   (.env, private keys, credentials, API tokens, or secret files). Exclude generated,
   ignored, binary, and secret files from routers. Never put secrets into ROUTER.md.
"""

_ROUTER_FORMAT = """# Router

## Purpose
Concise description of this repository/directory.

## Directories
- src/ — production source code and major application logic
- tests/ — automated tests

## Important Files
- main.py — FastAPI application startup and note CRUD endpoints
- models.py — persistent application data models

These entries are examples; include only real paths and descriptions verified by
reading this repository's files. A useful directory description might be:
- static/ — browser-side calendar rendering, note interactions, and API requests

"""

_CURRENT_AGENT_ONLY = """Use your current model and tools. Do not call a general-purpose external
model/API, change model configuration, or launch another coding-agent process
(such as codex exec or claude -p) recursively.
"""


def router_request_context(repo_root: Path) -> str:
    """Full instructions for a user who asked to create or update the routers."""
    root_router = router_path(repo_root, repo_root)
    if root_router is not None and root_router.name == "AGENTS.md":
        return """Git GPS router request.

The user's message asks you to create or update this repository's Git GPS routers.
This repository's routers are its AGENTS.md files (not ROUTER.md files). Do everything
else the message asks for as well. Ignore these instructions if the message clearly
means another kind of router (such as a web or network router), only quotes the
request, or says not to do it. If your role is read-only (such as a reviewer or
verifier), write nothing and ignore these instructions. Otherwise follow your usual
rules for approval, then:
1. Inspect the repository structure using your existing repository tools.
2. Read the important source files necessary to understand each major directory.
3. Do not create any ROUTER.md file. Update the existing AGENTS.md files instead.
4. Bring each existing AGENTS.md file's tables up to date: add missing paths, remove
   or correct entries whose path moved or is gone, and fix descriptions that no
   longer match the files. Keep entries that are still right, and keep each file's
   existing headings and table format.
5. Keep descriptions concise and functional. Avoid labels like "Python file" or
   "source files"; describe the behavior evidenced by the code.
6. Respect .gitignore where practical. Do not inspect or summarize obvious secrets
   (.env, private keys, credentials, API tokens, or secret files). Exclude generated,
   ignored, binary, and secret files from tables. Never put secrets into AGENTS.md.
7. In a wheelchair thread, deliver this as the thread's normal pull request. Elsewhere,
   leave the changes for the user to review unless they asked you to commit.

""" + _CURRENT_AGENT_ONLY + """
Repository root: """ + json.dumps(str(repo_root))
    return """Git GPS router request.

The user's message asks you to create or update this repository's Git GPS routers
(ROUTER.md files). Do everything else the message asks for as well. Ignore these
instructions if the message clearly means another kind of router (such as a web or
network router), only quotes the request, or says not to do it. If your role is
read-only (such as a reviewer or verifier), write nothing and ignore these
instructions. Otherwise follow your usual rules for approval, then:
""" + _ROUTER_STEPS + """7. Where routers already exist, bring them up to date instead of replacing them: add
   missing paths, remove or correct entries whose path moved or is gone, and fix
   descriptions that no longer match the files. Keep entries that are still right.
8. Add this rule to the repository's contributing guide, unless it is already there:
   "Any change that adds, moves, renames or deletes files, or changes what a file is for, must update the affected ROUTER.md in the same pull request."
   That is the first that exists of CONTRIBUTING.md, .github/CONTRIBUTING.md and
   docs/CONTRIBUTING.md; create a root CONTRIBUTING.md if there is none. If your
   starting instructions name a different repo law file, add the rule there as well.
9. In a wheelchair thread, deliver this as the thread's normal pull request. Elsewhere,
   leave the changes for the user to review unless they asked you to commit.

Use this supported format (paths are relative to the containing router):

""" + _ROUTER_FORMAT + _CURRENT_AGENT_ONLY + """
Repository root: """ + json.dumps(str(repo_root))


def bootstrap_context(repo_root: Path, executable: str) -> str:
    """Delegate preparation to the current coding turn, with no nested process."""
    return """Git GPS bootstrap required.

This repository does not contain a root ROUTER.md.

Before completing the user's task, you (the coding agent) must do the following in this SAME turn:
""" + _ROUTER_STEPS + """7. After creating routers, run Git GPS on the user's ORIGINAL task from the
   repository root shown below. Pass the original task unchanged as ONE argument
   in place of <original task>; quote it safely or use a subprocess argument list.
8. Inspect the returned relevant_paths and search_roots before broad repository
   search. Use those locations as the starting point for the task.
9. Continue and complete the user's ORIGINAL request. Router creation is only a
   preparation step and must not replace the user's task.

Use this supported format (paths are relative to the containing router):

""" + _ROUTER_FORMAT + """""" + _CURRENT_AGENT_ONLY + """If Git GPS cannot run, report a concise diagnostic and continue the original task.
The original user task is already available in this turn; it is not replaced here.

Repository root: """ + json.dumps(str(repo_root)) + """
Run after router creation:
""" + shlex.quote(executable) + ' route . "<original task>" --multi --top-k 4 --threshold 0.5 --json'


def findings_hash(missing: list, new: list) -> str:
    payload = json.dumps({"missing": missing, "new": new}, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def maybe_refresh(repo_root: Path, executable: str, host: str) -> None:
    stale = subprocess.run([executable, "stale", ".", "--json"], cwd=repo_root,
                           capture_output=True, text=True, timeout=10)
    if stale.returncode:
        raise RuntimeError("stale check failed")
    data = json.loads(stale.stdout)
    if (not isinstance(data, dict) or not isinstance(data.get("missing"), list)
            or not isinstance(data.get("new"), list)):
        raise ValueError("invalid stale response")
    missing, new = data["missing"], data["new"]
    if not missing and not new:
        return
    digest = findings_hash(missing, new)
    git_path = subprocess.run(["git", "rev-parse", "--git-path", "gitgps"], cwd=repo_root,
                              capture_output=True, text=True, timeout=3)
    if git_path.returncode or not git_path.stdout.strip():
        raise RuntimeError("git path unavailable")
    path = Path(git_path.stdout.strip())
    if not path.is_absolute():
        path = repo_root / path
    if path.joinpath("last-run.json").exists():
        try:
            last = json.loads(path.joinpath("last-run.json").read_text())
            if (last.get("findings_hash") == digest
                    and time.time() - last["finished_at"] < 3600):
                return
        except (ValueError, OSError, TypeError, KeyError):
            pass
    lock = path / "fixer.lock"
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime < 900:
            return
    except OSError:
        pass
    path.mkdir(parents=True, exist_ok=True)
    with open(path / "fixer.log", "wb") as log:
        subprocess.Popen([executable, "refresh-routers", str(repo_root), "--host", host],
                         cwd=repo_root, stdin=subprocess.DEVNULL, stdout=log,
                         stderr=subprocess.STDOUT, start_new_session=True)
    print("Git GPS hook: routers are out of date; refreshing them in the background.",
          file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    if os.environ.get("GIT_GPS_FIXER") == "1":
        return 0
    args = [] if argv is None else argv
    host = None
    scope_user = False
    bad_host = False
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--host":
            index += 1
            if index < len(args) and args[index] in ("claude", "codex"):
                if host is None:
                    host = args[index]
                else:
                    bad_host = True
            else:
                bad_host = True
        elif arg.startswith("--host="):
            value = arg.partition("=")[2]
            if value in ("claude", "codex") and host is None:
                host = value
            else:
                bad_host = True
        elif arg == "--scope":
            index += 1
            if index < len(args) and args[index] == "user":
                scope_user = True
            else:
                bad_host = True
        elif arg == "--scope=user":
            scope_user = True
        else:
            bad_host = True
        index += 1
    if bad_host:
        host = None
        print("Git GPS hook: unknown --host; background router refresh disabled.", file=sys.stderr)

    # A repo-local hook steps aside before consuming or interpreting the event.
    if host and not scope_user:
        try:
            if _registered(_user_config(host), user_scope=True):
                return 0
        except Exception:
            # Registration is only an optimisation; a broken config lookup must fail open.
            pass

    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            return 0
        prompt = event.get("prompt")
        cwd = event.get("cwd")
        if not isinstance(prompt, str) or not prompt.strip():
            return 0
        if not isinstance(cwd, str) or not cwd.strip():
            return 0
        inside_wheelchair = bool(os.environ.get("WHEELCHAIR_SESSION_TOKEN"))
        whole_request = False
        if inside_wheelchair:
            # A brief may list router work, so only the user's messages are searched.
            whole_request = not _FOLLOW_THROUGH.search(prompt)
            prompt = _normalise_prompt(prompt)
            if not prompt or prompt.startswith(("[wc:", "[card ")):
                return 0

        root_result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=cwd,
            capture_output=True, text=True, timeout=3,
        )
        if root_result.returncode:
            return 0
        root_text = root_result.stdout.strip()
        if not root_text or not Path(root_text).is_absolute():
            return 0
        repo_root = Path(root_text).resolve()
        if is_router_request(prompt, whole_request):
            print(router_request_context(repo_root))
            return 0
        executable = os.environ.get("GIT_GPS_EXECUTABLE")
        if executable:
            executable = os.path.expanduser(executable)
            if not Path(executable).is_absolute() and os.sep in executable:
                executable = str((repo_root / executable).resolve())
        else:
            running = Path(sys.argv[0])
            executable = str(running.resolve()) if running.name in ("git-gps", "git-gps.exe") and running.exists() else shutil.which("git-gps")
        root_router_md = repo_root / "ROUTER.md"
        has_regular_router_md = root_router_md.is_file()
        non_regular_router_md = root_router_md.exists() and not has_regular_router_md
        has_root_router = has_regular_router_md or (
            not non_regular_router_md and router_path(repo_root, repo_root) is not None
        )
        if inside_wheelchair and not has_root_router:
            return 0
        if not non_regular_router_md and not has_root_router:
            print(bootstrap_context(repo_root, executable or "git-gps"))
            if not executable:
                print("Git GPS hook: executable unavailable; routing requires git-gps or GIT_GPS_EXECUTABLE.",
                      file=sys.stderr)
            return 0
        if not executable:
            print("Git GPS hook: executable unavailable; skipping routing.", file=sys.stderr)
            return 0
        repo_registered = bool(host and _registered(_repo_config(repo_root, host)))
        refresh_allowed = bool(host and not inside_wheelchair and has_regular_router_md and (not scope_user or repo_registered))
        if refresh_allowed:
            try:
                maybe_refresh(repo_root, executable, host)
            except Exception:
                print("Git GPS hook: router check unavailable; continuing.", file=sys.stderr)
        result = subprocess.run(
            [executable, "route", ".", prompt, "--strategy", "jev", "--multi",
             "--top-k", "4", "--threshold", "0.5", "--json"],
            cwd=repo_root, capture_output=True, text=True, timeout=25,
        )
        if result.returncode:
            print("Git GPS hook: routing unavailable; continuing.", file=sys.stderr)
            return 0
        context = routing_context(result.stdout, repo_root)
        if context:
            print(context)
    except subprocess.TimeoutExpired:
        print("Git GPS hook: routing timed out; continuing.", file=sys.stderr)
    except Exception:
        # Never echo exception text, subprocess stderr, the prompt, or environment.
        print("Git GPS hook: routing unavailable; continuing.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
