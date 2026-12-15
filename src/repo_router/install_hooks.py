"""Install or remove Git GPS user-level prompt hooks."""

import json
import os
from pathlib import Path
import shutil
import sys

from repo_router.hook import is_gitgps_hook_command


def executable_path(executable: str | None = None) -> str:
    """Return the absolute path embedded in generated hook commands."""
    candidate = executable if executable is not None else sys.argv[0]
    resolved = Path(candidate).expanduser().resolve() if candidate else None
    if resolved and resolved.exists():
        return str(resolved)
    found = shutil.which("git-gps")
    return str(Path(found).resolve()) if found else str(resolved or Path("git-gps").resolve())


def _user_prompt_groups(data: dict) -> list:
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks
    groups = hooks.get("UserPromptSubmit")
    if not isinstance(groups, list):
        groups = []
        hooks["UserPromptSubmit"] = groups
    return groups


def _remove_gitgps(data: dict) -> bool:
    groups = _user_prompt_groups(data)
    original = json.dumps(data, ensure_ascii=False)
    kept = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            kept.append(group)
            continue
        entries = [entry for entry in group["hooks"]
                   if not (isinstance(entry, dict) and entry.get("type") == "command"
                           and isinstance(entry.get("command"), str)
                           and is_gitgps_hook_command(entry["command"]))]
        if entries:
            updated = dict(group)
            updated["hooks"] = entries
            kept.append(updated)
    data["hooks"]["UserPromptSubmit"] = kept
    return json.dumps(data, ensure_ascii=False) != original


def _targets(host: str, claude_dirs: list[str], codex_dirs: list[str]) -> list[tuple[str, Path]]:
    targets = []
    if host in ("claude", "all"):
        dirs = claude_dirs or [os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")]
        targets.extend(("claude", Path(directory).expanduser() / "settings.json") for directory in dirs)
    if host in ("codex", "all"):
        dirs = codex_dirs or [os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")]
        targets.extend(("codex", Path(directory).expanduser() / "hooks.json") for directory in dirs)
    return targets


def install_hooks(host: str = "all", claude_dirs: list[str] | None = None,
                  codex_dirs: list[str] | None = None, uninstall: bool = False,
                  executable: str | None = None) -> int:
    """Process user config targets, printing one safe status line per target."""
    claude_dirs = claude_dirs or []
    codex_dirs = codex_dirs or []
    command_path = executable_path(executable)
    if "/worktrees/" in command_path:
        print("Warning: install points at a checkout that may be deleted.", file=sys.stderr)
    api_key_name = "OPENROUTER_" + "API_KEY"
    if not os.environ.get(api_key_name):
        print("Warning: OPENROUTER_API_KEY is unset; Git GPS routing may not work.", file=sys.stderr)
    errors = 0
    for target_host, path in _targets(host, claude_dirs, codex_dirs):
        if uninstall and not path.exists():
            print(f"{path}: nothing to remove")
            continue
        try:
            if path.exists():
                raw = path.read_text(encoding="utf-8")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError
            else:
                raw = None
                data = {}
            before = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            removed = _remove_gitgps(data)
            if not uninstall:
                entry = {"type": "command", "command": f'"{command_path}" hook --host {target_host} --scope user', "timeout": 120}
                group = {"hooks": [entry]}
                if target_host == "codex":
                    group["statusMessage"] = "Routing prompt with Git GPS"
                data["hooks"]["UserPromptSubmit"].append(group)
            content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            if raw is not None and content == raw:
                print(f"{path}: already up to date")
                continue
            if uninstall and not removed:
                print(f"{path}: nothing to remove")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                shutil.copyfile(path, Path(str(path) + ".bak"))
            path.write_text(content, encoding="utf-8")
            print(f"{path}: {'removed' if uninstall else 'installed'}")
            if target_host == "codex" and not uninstall:
                print("Trust this hook again in Codex's /hooks menu.")
        except (OSError, UnicodeError, ValueError, TypeError):
            errors += 1
            print(f"{path}: error")
    return 1 if errors else 0
