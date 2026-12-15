"""Local, content-free router staleness checks."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from repo_router import bootstrap
from repo_router.parser import DirectoryEntry, parse_router


class StalenessError(Exception):
    """The repository could not be checked for stale router entries."""


def gitgps_dir(root: Path) -> Path:
    try:
        result = subprocess.run(["git", "rev-parse", "--git-path", "gitgps"], cwd=root,
                                capture_output=True, text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        raise StalenessError("cannot inspect repository") from None
    path = Path(result.stdout.strip())
    return path if path.is_absolute() else root / path


def _atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def write_snapshot(root: Path, paths: list[str]) -> None:
    _atomic_json(gitgps_dir(root) / "snapshot.json", sorted(paths))


def _git_candidates(root: Path) -> list[str]:
    try:
        result = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                                cwd=root, capture_output=True, timeout=5, check=True)
        paths = sorted(set(os.fsdecode(p) for p in result.stdout.split(b"\0") if p))
        if not paths:
            return []
        ignored = subprocess.run(["git", "check-ignore", "--no-index", "--stdin", "-z"],
                                 input=b"\0".join(os.fsencode(p) for p in paths) + b"\0",
                                 cwd=root, capture_output=True, timeout=5)
        if ignored.returncode not in (0, 1):
            raise StalenessError("cannot inspect repository")
        excluded = {os.fsdecode(p) for p in ignored.stdout.split(b"\0") if p}
    except StalenessError:
        raise
    except (OSError, subprocess.SubprocessError):
        raise StalenessError("cannot inspect repository") from None

    files: set[str] = set()
    for name in paths:
        path = Path(name)
        if name in excluded or not bootstrap._safe_path(path) or path.name == "ROUTER.md":
            continue
        if path.suffix.lower() not in bootstrap.TEXT_SUFFIXES and path.name not in {"Dockerfile", "Makefile", "Procfile"}:
            continue
        source = root / path
        components = Path(name).parts
        current = root
        has_symlink = False
        for component in components:
            current = current / component
            if current.is_symlink():
                has_symlink = True
                break
        if has_symlink:
            continue
        # `is_file` follows symlinks; reject them above and never open/read candidates.
        if not source.is_file():
            continue
        files.add(path.as_posix())
    candidates = set(files)
    for name in files:
        for parent in Path(name).parents:
            if parent == Path("."):
                break
            if bootstrap._safe_path(parent):
                candidates.add(parent.as_posix() + "/")
    return sorted(candidates)


def candidate_paths(root: Path) -> list[str]:
    return _git_candidates(root)


def findings_hash(findings: dict) -> str:
    payload = json.dumps({"missing": findings["missing"], "new": findings["new"]},
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _reachable(root: Path) -> tuple[list[tuple[str, Path, object]], set[Path], set[Path]]:
    root_router = root / "ROUTER.md"
    if root_router.is_symlink() or not root_router.is_file():
        raise StalenessError("root ROUTER.md is absent or unusable")
    found: list[tuple[str, Path, object]] = []
    reachable_dirs: set[Path] = set()
    listed_targets: set[Path] = set()
    pending = [root]
    visited: set[Path] = set()
    while pending:
        directory = pending.pop()
        resolved_dir = directory.resolve()
        if resolved_dir in visited:
            continue
        visited.add(resolved_dir)
        router = resolved_dir / "ROUTER.md"
        try:
            if router.is_symlink() or not router.is_file():
                raise OSError("not a regular router file")
            contents = router.read_text(encoding="utf-8")
            document = parse_router(contents)
        except (OSError, UnicodeError, ValueError):
            if resolved_dir == root:
                raise StalenessError("root ROUTER.md is unreadable or unparseable") from None
            continue
        reachable_dirs.add(resolved_dir)
        for entry in [*document.directories, *document.files]:
            target = (resolved_dir / entry.path).resolve()
            if not target.is_relative_to(root):
                continue
            listed_targets.add(target)
            router_name = (resolved_dir / "ROUTER.md").relative_to(root).as_posix()
            found.append((router_name, target, entry))
            if isinstance(entry, DirectoryEntry):
                nested_router = target / "ROUTER.md"
                if target.is_dir() and nested_router.is_file() and not nested_router.is_symlink():
                    pending.append(target)
    return found, reachable_dirs, listed_targets


def check_staleness(root: Path) -> dict:
    root = root.resolve()
    try:
        entries, reachable, listed = _reachable(root)
        candidates = candidate_paths(root)
    except StalenessError:
        raise
    except (OSError, subprocess.SubprocessError):
        raise StalenessError("cannot inspect repository") from None
    missing = []
    for router_name, target, entry in entries:
        if not target.exists():
            missing.append({"router": router_name, "entry": entry.path})
    missing.sort(key=lambda item: (item["router"], item["entry"]))
    snapshot = gitgps_dir(root) / "snapshot.json"
    if not snapshot.exists():
        write_snapshot(root, candidates)
        new: list[str] = []
    else:
        try:
            old = set(json.loads(snapshot.read_text(encoding="utf-8")))
        except (OSError, UnicodeError, ValueError):
            raise StalenessError("cannot read snapshot") from None
        new = []
        for path in candidates:
            if path in old:
                continue
            is_dir = path.endswith("/")
            relative = Path(path.rstrip("/"))
            parent = (root / relative.parent).resolve()
            target = (root / path.rstrip("/")).resolve()
            if parent in reachable and target not in listed:
                new.append(path)
    return {"missing": missing, "new": sorted(new)}
