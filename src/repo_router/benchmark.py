"""Offline-friendly routing benchmark runner."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from repo_router.decision import KeywordRoutingStrategy
from repo_router.engine import route_repository, route_repository_multi
from repo_router import jev
from repo_router.jev import JevRoutingStrategy, openrouter_api_key


class RecordingStrategy:
    """Forward decisions while collecting per-invocation timing and usage."""
    def __init__(self, strategy, hosted):
        self.strategy, self.hosted = strategy, hosted
        self.invocations = []

    def decide(self, task, entries):
        entries = list(entries)
        return self._invoke("decide", (task, entries), hosted=bool(entries))

    def decide_many(self, task, entries, **kwargs):
        entries = list(entries)
        return self._invoke("decide_many", (task, entries), kwargs, hosted=bool(entries))

    def _invoke(self, method, args, kwargs=None, hosted=False):
        row = {"hosted": self.hosted and hosted, "usage": None, "seconds": 0.0}
        started = time.perf_counter()
        try:
            result = getattr(self.strategy, method)(*args, **(kwargs or {}))
            if row["hosted"]:
                metadata = self.decision_metadata()
                row["usage"] = metadata.get("usage") if isinstance(metadata, dict) else None
            return result
        finally:
            row["seconds"] = time.perf_counter() - started
            self.invocations.append(row)

    def decision_metadata(self):
        provider = getattr(self.strategy, "decision_metadata", None)
        return provider() if callable(provider) else None


def _git(root):
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
        return result.stdout.strip() if result.returncode == 0 else None
    except Exception:
        return None


def _hash_routers(root):
    digest = hashlib.sha256()
    root = Path(root)
    for path in sorted((p for p in root.rglob("ROUTER.md") if ".git" not in p.relative_to(root).parts), key=lambda p: p.relative_to(root).as_posix()):
        rel = path.relative_to(root).as_posix().encode()
        digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _load_tasks(path, repo):
    try: data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc: raise ValueError(f"cannot read task file {path}: {exc}")
    if not isinstance(data, dict): raise ValueError("task file top level must be an object")
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks: must be a non-empty list")
    seen = set()
    for item in tasks:
        ident = item.get("id", "<missing id>") if isinstance(item, dict) else "<invalid task>"
        if not isinstance(item, dict):
            raise ValueError(f"{ident}: task must be an object")
        if not isinstance(ident, str) or not ident.strip():
            raise ValueError("<missing id>: id must be non-empty")
        if ident in seen:
            raise ValueError(f"{ident}: duplicate task id")
        seen.add(ident)
        if not isinstance(item.get("task"), str) or not item["task"].strip():
            raise ValueError(f"{ident}: task must be non-empty")
        expected = item.get("expected")
        if not isinstance(expected, list) or not expected or any(not isinstance(p, str) or not p for p in expected):
            raise ValueError(f"{ident}: expected must contain one or more file paths")
        for rel in expected:
            candidate = Path(rel)
            if candidate.is_absolute() or ".." in candidate.parts or candidate.as_posix() != rel:
                raise ValueError(f"{ident}: expected path must be normalized and repository-relative: {rel}")
            if not (Path(repo) / candidate).is_file():
                raise ValueError(f"{ident}: expected path is not a file: {rel}")
    return data


def _inside(directory, expected):
    return bool(directory and directory not in ("", ".") and any(Path(e).as_posix().startswith(Path(directory).as_posix().rstrip("/") + "/") for e in expected))


def _score(paths, roots, expected):
    file_hit = any(p in expected for p in paths)
    area_hit = file_hit or any(_inside(p, expected) for p in list(paths) + list(roots))
    return file_hit, area_hit


def _usage(invocations):
    calls = [x for x in invocations if x["hosted"]]
    if not calls:
        return 0, 0, 0, 0, 0
    fields = {"input_tokens": ("input_tokens", "prompt_tokens"), "output_tokens": ("output_tokens", "completion_tokens"), "cost": ("cost",)}
    values = {}
    for name, aliases in fields.items():
        vals = []
        for call in calls:
            usage = call["usage"]
            value = next((usage[a] for a in aliases if isinstance(usage, dict) and a in usage), None)
            vals.append(value)
        values[name] = sum(vals) if all(v is not None for v in vals) else None
    total = values["input_tokens"] + values["output_tokens"] if values["input_tokens"] is not None and values["output_tokens"] is not None else None
    return len(calls), values["input_tokens"], values["output_tokens"], total, values["cost"]


def _record(repo, item, mode):
    hosted = mode.startswith("jev")
    strategy = RecordingStrategy(JevRoutingStrategy() if hosted else KeywordRoutingStrategy(), hosted)
    start = time.perf_counter()
    try:
        if mode == "jev-multi":
            result = route_repository_multi(repo, item["task"], strategy, top_k=4, threshold=0.5, max_nodes=20)
            paths, roots, status = result.paths, result.search_roots, result.status.value
        else:
            result = route_repository(repo, item["task"], strategy)
            paths, roots, status = ([result.path] if result.path else []), [result.search_root], result.status.value
        error = None
    except Exception as exc:
        paths, roots, status = [], [], "error"
        error = f"{type(exc).__name__}: {exc}"
    total_seconds = time.perf_counter() - start
    calls, inputs, outputs, tokens, cost = _usage(strategy.invocations)
    file_hit, area_hit = _score(paths, roots, item["expected"])
    precision = (sum(p in item["expected"] for p in paths) / len(paths)) if mode == "jev-multi" and paths else None
    return {"id": item["id"], "mode": mode, "status": status, "paths": paths, "search_roots": roots,
            "total_seconds": total_seconds, "strategy_seconds": sum(x["seconds"] for x in strategy.invocations),
            "calls": calls, "input_tokens": inputs, "output_tokens": outputs, "total_tokens": tokens,
            "cost": cost, "file_hit": file_hit, "area_hit": area_hit, "precision": precision,
            "hook_timeout": mode == "jev-multi" and total_seconds > 25, "error": error}


def _summary(records, mode):
    rows = [r for r in records if r["mode"] == mode]
    n = len(rows)
    precisions = [r["precision"] for r in rows if r["precision"] is not None]
    costs = [r["cost"] for r in rows if r["cost"] is not None]
    return {"tasks": n, "file_hit_pct": 100 * sum(r["file_hit"] for r in rows) / n if n else 0,
            "area_hit_pct": 100 * sum(r["area_hit"] for r in rows) / n if n else 0,
            "average_precision": sum(precisions) / len(precisions) if precisions else None,
            "precision_routes": len(precisions), "median_seconds": statistics.median(r["total_seconds"] for r in rows) if rows else 0,
            "slowest_seconds": max((r["total_seconds"] for r in rows), default=0),
            "median_strategy_share": statistics.median((r["strategy_seconds"] / r["total_seconds"] if r["total_seconds"] else 0) for r in rows) if rows else 0,
            "hosted_calls": sum(r["calls"] for r in rows), "total_tokens": sum(r["total_tokens"] or 0 for r in rows),
            "tokens_routes": sum(r["total_tokens"] is not None for r in rows), "average_cost": sum(costs) / len(costs) if costs else None,
            "cost_routes": len(costs), "total_cost": sum(costs) if costs else None, "timeouts": sum(r["hook_timeout"] for r in rows),
            "errors": sum(r["error"] is not None for r in rows)}


def _print_report(repo, tasks_file, records, summaries, compare=None, gitgps_commit=None):
    print(f"repository: {repo}\ntasks_file: {tasks_file}\ngitgps_commit: {gitgps_commit or 'unknown'}\ndate: {datetime.now(timezone.utc).date().isoformat()}")
    for mode, s in summaries.items():
        print(f"\n{mode}: {s['tasks']} tasks; file-hit {s['file_hit_pct']:.1f}%; area-hit {s['area_hit_pct']:.1f}%; ", end="")
        precision = f"average precision {s['average_precision']:.1%} ({s['precision_routes']} of {s['tasks']} routes returned a file); " if mode == "jev-multi" else ""
        tokens = s['total_tokens'] if s['tokens_routes'] else 'not reported'
        print(f"{precision}median {s['median_seconds']:.3f}s; slowest {s['slowest_seconds']:.3f}s; median strategy share {s['median_strategy_share']:.1%}; hosted calls {s['hosted_calls']}; total tokens {tokens} ({s['tokens_routes']} of {s['tasks']} routes reported); average cost {s['average_cost'] if s['average_cost'] is not None else 'not reported'} ({s['cost_routes']} of {s['tasks']} routes reported); total cost {s['total_cost'] if s['total_cost'] is not None else 'not reported'} ({s['cost_routes']} of {s['tasks']} routes reported); estimated hook timeouts {s['timeouts']}; errors {s['errors']}")
    misses = [r for r in records if not r["file_hit"]]
    if misses:
        print("\nmisses:")
        for r in misses: print(f"- {r['id']} ({r['mode']}): {r['paths'] or r['search_roots']}")
    errors = [r for r in records if r["error"]]
    if errors:
        print("errors:")
        for r in errors: print(f"- {r['id']} ({r['mode']}): {r['error']}")
    if compare is not None:
        print("\ncomparison:")
        for mode, now in summaries.items():
            old = compare.get("modes", {}).get(mode)
            if old is not None:
                print(f"{mode}:")
                for key, value in now.items():
                    before = old.get(key)
                    if key.endswith("_pct"): before, value = f"{before:.1f}%", f"{value:.1f}%"
                    elif key.endswith("_seconds"): before, value = f"{before:.3f}s", f"{value:.3f}s"
                    elif key in ("average_precision", "median_strategy_share"):
                        before = "not reported" if before is None else f"{before:.1%}"
                        value = "not reported" if value is None else f"{value:.1%}"
                    elif before is None: before = "not reported"
                    elif value is None: value = "not reported"
                    print(f"- {key}: {before} -> {value}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="git-gps bench")
    parser.add_argument("repository")
    parser.add_argument("tasks_file")
    parser.add_argument("--modes", default="keyword,jev,jev-multi")
    parser.add_argument("--out")
    parser.add_argument("--compare")
    args = parser.parse_args(argv)
    modes = args.modes.split(",")
    allowed = ("keyword", "jev", "jev-multi")
    if not modes or any(m not in allowed for m in modes) or len(set(modes)) != len(modes): parser.error("--modes must be a comma-separated subset of keyword,jev,jev-multi")
    try:
        data = _load_tasks(args.tasks_file, args.repository)
    except Exception as exc:
        print(f"git-gps: {exc}", file=sys.stderr)
        return 1
    compared = None
    if args.compare:
        try: compared = json.loads(Path(args.compare).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"git-gps: cannot read comparison file: {exc}", file=sys.stderr); return 1
        if not isinstance(compared, dict) or compared.get("version") != 1:
            print("git-gps: comparison file version must be 1", file=sys.stderr); return 1
    repo_commit = _git(args.repository)
    if data.get("commit") and data["commit"] != repo_commit: print(f"warning: task file commit {data['commit']} differs from repository HEAD {repo_commit}")
    started_at = datetime.now(timezone.utc).isoformat()
    gitgps_commit = _git(Path(__file__).resolve().parent) or "unknown"
    current = {"repository": data.get("repository"), "tasks_sha256": hashlib.sha256(Path(args.tasks_file).read_bytes()).hexdigest(),
               "routers_sha256": _hash_routers(args.repository), "jev_model": os.environ.get("JEV_MODEL", jev.DEFAULT_MODEL)}
    if compared is not None:
        for key, value in current.items():
            if compared.get(key) != value: print(f"warning: {key} differs: {compared.get(key)} -> {value}")
    if any(m != "keyword" for m in modes) and not openrouter_api_key():
        print("Jev modes skipped: no OpenRouter API key available.")
        modes = [m for m in modes if m == "keyword"]
    if not modes:
        print("git-gps: no benchmark modes left to run", file=sys.stderr); return 1
    records = [_record(args.repository, item, mode) for item in data["tasks"] for mode in modes]
    summaries = {mode: _summary(records, mode) for mode in modes}
    _print_report(args.repository, args.tasks_file, records, summaries, compared, gitgps_commit)
    if args.out:
        package = Path(__file__).resolve().parents[2]
        payload = {"version": 1, **current, "tasks_file": str(args.tasks_file), "task_ids": [x["id"] for x in data["tasks"]],
                   "gitgps_commit": gitgps_commit, "repository_commit": repo_commit,
                   "started_at": started_at, "modes": summaries, "records": records}
        Path(args.out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0
