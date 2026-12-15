import json
import os
from pathlib import Path
import subprocess

import pytest

from repo_router import cli
from repo_router.staleness import check_staleness, findings_hash


def repo(tmp_path):
    root = tmp_path
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


def put(root, path, text="x\n"):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def stage(root, *paths):
    subprocess.run(["git", "add", "--", *paths], cwd=root, check=True)


def seed_snapshot(root):
    check_staleness(root)


def test_missing_entries_and_existing_plain_directory(tmp_path):
    root = repo(tmp_path)
    put(root, "ROUTER.md", "## Directories\n- absent/ — gone\n- plain/ — plain\n## Important Files\n- lost.py — gone\n")
    put(root, "plain/keep.py")
    stage(root, "ROUTER.md", "plain/keep.py")
    result = check_staleness(root)
    assert result["missing"] == [
        {"router": "ROUTER.md", "entry": "absent/"},
        {"router": "ROUTER.md", "entry": "lost.py"},
    ]


def test_new_paths_only_at_reachable_router_levels(tmp_path):
    root = repo(tmp_path)
    put(root, "ROUTER.md", "## Directories\n- src/ — code\n- tests/ — tests\n## Important Files\n")
    put(root, "src/ROUTER.md", "## Directories\n## Important Files\n")
    put(root, "orphan/ROUTER.md", "## Directories\n## Important Files\n")
    put(root, "base.py")
    put(root, "src/base.py")
    put(root, "tests/base.py")
    put(root, "orphan/base.py")
    stage(root, "ROUTER.md", "src/ROUTER.md", "orphan/ROUTER.md", "base.py", "src/base.py", "tests/base.py", "orphan/base.py")
    seed_snapshot(root)
    put(root, "new.py")
    put(root, "newdir/child.py")
    put(root, "src/new.py")
    put(root, "src/newdir/child.py")
    put(root, "tests/newdir/x.py")
    put(root, "orphan/new.py")
    result = check_staleness(root)
    assert result["new"] == ["new.py", "newdir/", "src/new.py", "src/newdir/"]


def test_listed_targets_filtered_candidates_and_symlink(tmp_path):
    root = repo(tmp_path)
    put(root, "ROUTER.md", "## Directories\n- listed/ — covered\n## Important Files\n- known.py — known\n")
    put(root, "listed/base.py")
    put(root, "known.py")
    put(root, ".env.production.json")
    put(root, "service-account.json")
    put(root, "secrets.py")
    put(root, "blob.bin")
    put(root, "link.py")
    (root / "link.py").unlink()
    (root / "link.py").symlink_to("known.py")
    put(root, "ignored.py")
    put(root, ".gitignore", "ignored.py\n")
    stage(root, "ROUTER.md", "listed/base.py", "known.py", ".env.production.json", "service-account.json", "secrets.py", "blob.bin", ".gitignore")
    seed_snapshot(root)
    put(root, "listed/new.py")
    put(root, "new/allowed.py")
    put(root, "new/.env.production.json")
    put(root, "new/service-account.json")
    put(root, "new/secrets.py")
    put(root, "new/blob.bin")
    put(root, "Makefile")
    put(root, "new/ignored.py")
    result = check_staleness(root)
    assert result["new"] == ["Makefile", "new/"]


def test_first_run_snapshot_hash_and_cli_json(tmp_path, capsys):
    root = repo(tmp_path)
    put(root, "ROUTER.md", "## Directories\n## Important Files\n")
    put(root, "a.py")
    stage(root, "ROUTER.md", "a.py")
    result = check_staleness(root)
    assert result == {"missing": [], "new": []}
    snapshot = json.loads((root / ".git/gitgps/snapshot.json").read_text())
    assert snapshot == ["a.py"]
    assert findings_hash(result) == findings_hash({"new": [], "missing": []})
    put(root, "b.py")
    stage(root, "b.py")
    assert cli.main(["stale", str(root), "--json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {"missing": [], "new": ["b.py"]}


def test_no_root_router_cli_error(tmp_path, capsys):
    root = repo(tmp_path)
    assert cli.main(["stale", str(root), "--json"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("git-gps: root ROUTER.md")


def test_candidate_contents_are_never_read(tmp_path, monkeypatch):
    root = repo(tmp_path)
    put(root, "ROUTER.md", "## Directories\n## Important Files\n")
    put(root, "source.py", "must not be read")
    stage(root, "ROUTER.md", "source.py")
    seed_snapshot(root)
    original_open = Path.open

    def guarded_open(path, *args, **kwargs):
        if path.resolve() == (root / "source.py").resolve():
            raise AssertionError("candidate contents were read")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    assert check_staleness(root) == {"missing": [], "new": []}
