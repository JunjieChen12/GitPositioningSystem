"""Install or remove Git GPS user-level prompt hooks."""

import json
import os
from pathlib import Path
import shutil
import sys

from repo_router.hook import is_gitgps_hook_command
from repo_router.jev import KEY_FILE, openrouter_api_key


def executable_path(executable: str | None = None) -> str | None:
    """Return the absolute path embedded in generated hook commands."""
    if executable is not None:
        return os.path.abspath(os.fspath(executable))

    candidate = Path(sys.argv[0]) if sys.argv and sys.argv[0] else None
    if candidate is not None and candidate.name == "git-gps" and candidate.exists():
        return str(candidate.resolve())

    found = shutil.which("git-gps")
    return str(Path(found).resolve()) if found else None


def _targets(host: str, claude_dirs: list[str], codex_dirs: list[str]):
    """Yield target host, path, label and an optional path-resolution error."""
    for target_host, supplied, variable, default_dir, filename in (
        ("claude", claude_dirs, "CLAUDE_CONFIG_DIR", ".claude", "settings.json"),
        ("codex", codex_dirs, "CODEX_HOME", ".codex", "hooks.json"),
    ):
        if host not in (target_host, "all"):
            continue

        if supplied:
            directories = supplied
        elif os.environ.get(variable):
            directories = [os.environ[variable]]
        else:
            try:
                directories = [str(Path.home() / default_dir)]
            except Exception:
                label = f"~/{default_dir}/{filename}"
                yield target_host, None, label, "could not determine home directory"
                continue

        for directory in directories:
            label = f"{directory}/{filename}"
            try:
                path = Path(directory).expanduser() / filename
            except Exception:
                yield target_host, None, label, "could not resolve target directory"
            else:
                yield target_host, path, str(path), None


def _container_error(data: dict) -> str | None:
    hooks = data.get("hooks")
    if "hooks" in data and not isinstance(hooks, dict):
        return "hooks must be an object"
    if isinstance(hooks, dict) and "UserPromptSubmit" in hooks:
        if not isinstance(hooks["UserPromptSubmit"], list):
            return "hooks.UserPromptSubmit must be a list"
    return None


def _remove_gitgps(data: dict) -> bool:
    """Remove matching entries, dropping only groups emptied by that removal."""
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return False
    groups = hooks.get("UserPromptSubmit")
    if not isinstance(groups, list):
        return False

    removed = False
    kept = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            kept.append(group)
            continue

        entries = []
        group_removed = False
        for entry in group["hooks"]:
            is_gitgps = (
                isinstance(entry, dict)
                and entry.get("type") == "command"
                and isinstance(entry.get("command"), str)
                and is_gitgps_hook_command(entry["command"])
            )
            if is_gitgps:
                group_removed = True
            else:
                entries.append(entry)

        if not group_removed:
            kept.append(group)
        else:
            removed = True
            if entries:
                updated = dict(group)
                updated["hooks"] = entries
                kept.append(updated)

    if removed:
        hooks["UserPromptSubmit"] = kept
    return removed


def install_hooks(host: str = "all", claude_dirs: list[str] | None = None,
                  codex_dirs: list[str] | None = None, uninstall: bool = False,
                  executable: str | None = None) -> int:
    """Process user config targets, printing one safe status line per target."""
    claude_dirs = claude_dirs or []
    codex_dirs = codex_dirs or []

    command_path = None if uninstall else executable_path(executable)
    if not uninstall and command_path is None:
        print("git-gps: error: could not locate git-gps executable", file=sys.stderr)
        return 1

    if not uninstall:
        if "/worktrees/" in command_path:
            print("Warning: install points at a checkout that may be deleted.", file=sys.stderr)
        if not openrouter_api_key():
            print("Warning: OPENROUTER_API_KEY is not set here; the hook does not read "
                  f"~/.bashrc, so put the key in {KEY_FILE} (chmod 600).", file=sys.stderr)

    errors = 0
    for target_host, path, label, target_error in _targets(host, claude_dirs, codex_dirs):
        if target_error is not None:
            errors += 1
            print(f"{label}: error: {target_error}")
            continue

        try:
            if uninstall and not path.exists():
                print(f"{path}: nothing to remove")
                continue

            if path.exists():
                raw = path.read_text(encoding="utf-8")
                try:
                    data = json.loads(raw)
                except (ValueError, RecursionError):
                    errors += 1
                    print(f"{path}: error: invalid JSON")
                    continue
                if not isinstance(data, dict):
                    errors += 1
                    print(f"{path}: error: top-level JSON value must be an object")
                    continue
            else:
                raw = None
                data = {}

            container_error = _container_error(data)
            if container_error is not None:
                errors += 1
                print(f"{path}: error: {container_error}")
                continue

            removed = _remove_gitgps(data)
            if uninstall:
                if not removed:
                    print(f"{path}: nothing to remove")
                    continue
            else:
                hooks = data.setdefault("hooks", {})
                groups = hooks.setdefault("UserPromptSubmit", [])
                entry = {
                    "type": "command",
                    "command": f'"{command_path}" hook --host {target_host} --scope user',
                    "timeout": 120,
                }
                if target_host == "codex":
                    # Codex reads statusMessage on the hook entry itself.
                    entry["statusMessage"] = "Routing prompt with Git GPS"
                groups.append({"hooks": [entry]})

            content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            if raw is not None and content == raw:
                print(f"{path}: already up to date")
                continue

            path.parent.mkdir(parents=True, exist_ok=True)
            if raw is not None:
                shutil.copyfile(path, Path(str(path) + ".bak"))
            path.write_text(content, encoding="utf-8")
            print(f"{path}: {'removed' if uninstall else 'installed'}")
            if target_host == "codex" and not uninstall:
                print("Trust this hook again in Codex's /hooks menu.")
        except (OSError, UnicodeError, ValueError, TypeError, RecursionError):
            errors += 1
            print(f"{path}: error: could not process file")

    return 1 if errors else 0
