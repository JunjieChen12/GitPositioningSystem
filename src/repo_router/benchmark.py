"""Offline-friendly routing benchmark runner."""

import argparse
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
from urllib.error import HTTPError

from repo_router.decision import KeywordRoutingStrategy
from repo_router.engine import route_repository, route_repository_multi
from repo_router import jev
from repo_router.jev import JevConnectionError, JevResponseError, JevRoutingStrategy, openrouter_api_key

# shortcut: one fixed wait that ignores Retry-After, honor the header if rate limits outlast it
RETRY_WAIT_SECONDS = 1.0


def _is_temporary(exc):
    """Whether a hosted call failed on the network, a rate limit, or a server error."""
    if isinstance(exc, JevConnectionError):
        return True
    # Jev hides the transport error it wraps with "from None", but __context__ keeps it.
    source = exc.__context__ if isinstance(exc, JevResponseError) else None
    if isinstance(source, HTTPError):
        return source.code == 429 or source.code >= 500
    return isinstance(source, HTTPException)


class RecordingStrategy:
    """Forward decisions while collecting per-invocation timing and usage."""
    def __init__(self, strategy, hosted):
        self.strategy, self.hosted = strategy, hosted
        self.invocations = []
        self.retries = 0
        self.retry_seconds = 0.0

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
            try:
                result = getattr(self.strategy, method)(*args, **(kwargs or {}))
            except Exception as exc:
                if not row["hosted"] or not _is_temporary(exc):
                    raise
                time.sleep(RETRY_WAIT_SECONDS)
                # Time only the second attempt, so one network failure does not distort the results.
                retried = time.perf_counter()
                self.retries += 1
                self.retry_seconds += retried - started
                started = retried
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
    resolved_root = root.resolve()
    candidates = []
    for name in ("ROUTER.md", "AGENTS.md"):
        for path in root.rglob(name):
            if ".git" in path.relative_to(root).parts:
                continue
            if name == "AGENTS.md":
                if not path.is_file():
                    continue
                try:
                    if not path.resolve().is_relative_to(resolved_root):
                        continue
                except (OSError, RuntimeError):
                    continue
            candidates.append(path)
    for path in sorted(candidates, key=lambda p: p.relative_to(root).as_posix()):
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


def _record(repo, item, mode, run=1):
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
    total_seconds = time.perf_counter() - start - strategy.retry_seconds
    calls, inputs, outputs, tokens, cost = _usage(strategy.invocations)
    file_hit, area_hit = _score(paths, roots, item["expected"])
    precision = (sum(p in item["expected"] for p in paths) / len(paths)) if mode == "jev-multi" and paths else None
    return {"id": item["id"], "mode": mode, "run": run, "status": status, "paths": paths, "search_roots": roots,
            "total_seconds": total_seconds, "strategy_seconds": sum(x["seconds"] for x in strategy.invocations),
            "calls": calls, "retries": strategy.retries, "input_tokens": inputs, "output_tokens": outputs, "total_tokens": tokens,
            "cost": cost, "file_hit": file_hit, "area_hit": area_hit, "precision": precision,
            "hook_timeout": mode == "jev-multi" and total_seconds > 25, "error": error}


def _summary(records, mode):
    rows = [r for r in records if r["mode"] == mode]
    n = len(rows)
    precisions = [r["precision"] for r in rows if r["precision"] is not None]
    hosted_rows = [r for r in rows if r["calls"] > 0]
    tokens = [r["total_tokens"] for r in hosted_rows if r["total_tokens"] is not None]
    costs = [r["cost"] for r in hosted_rows if r["cost"] is not None]
    return {"tasks": len({r["id"] for r in rows}), "routes": n, "file_hit_pct": 100 * sum(r["file_hit"] for r in rows) / n if n else 0,
            "area_hit_pct": 100 * sum(r["area_hit"] for r in rows) / n if n else 0,
            "average_precision": sum(precisions) / len(precisions) if precisions else None,
            "precision_routes": len(precisions), "median_seconds": statistics.median(r["total_seconds"] for r in rows) if rows else 0,
            "slowest_seconds": max((r["total_seconds"] for r in rows), default=0),
            "median_strategy_share": statistics.median((r["strategy_seconds"] / r["total_seconds"] if r["total_seconds"] else 0) for r in rows) if rows else 0,
            "hosted_calls": sum(r["calls"] for r in rows),
            "retries": sum(r["retries"] for r in rows),
            "total_tokens": sum(tokens) if tokens else (0 if not hosted_rows else None),
            "tokens_routes": len(tokens),
            "average_cost": sum(costs) / len(costs) if costs else (0 if not hosted_rows else None),
            "cost_routes": len(costs), "total_cost": sum(costs) if costs else (0 if not hosted_rows else None),
            "timeouts": sum(r["hook_timeout"] for r in rows),
            "errors": sum(r["error"] is not None for r in rows)}


def _compare_value(key, value):
    if value is None:
        return "not reported"
    if key.endswith("_pct"):
        return f"{value:.1f}%"
    if key.endswith("_seconds"):
        return f"{value:.3f}s"
    if key in ("average_precision", "median_strategy_share"):
        return f"{value:.1%}"
    if key in ("average_cost", "total_cost"):
        return f"{value:.6f}"
    return str(value)


def _print_report(repo, tasks_file, records, summaries, compare=None, gitgps_commit=None, repeat=1):
    print(f"repository: {repo}\ntasks_file: {tasks_file}\ngitgps_commit: {gitgps_commit or 'unknown'}\ndate: {datetime.now(timezone.utc).date().isoformat()}")
    for mode, s in summaries.items():
        print(f"\n{mode}: {s['tasks']} tasks{f' x {repeat} runs' if repeat > 1 else ''}; file-hit {s['file_hit_pct']:.1f}%; area-hit {s['area_hit_pct']:.1f}%; ", end="")
        precision = (f"average precision {s['average_precision']:.1%}" if s['average_precision'] is not None else "average precision not reported") + f" ({s['precision_routes']} of {s['routes']} routes returned a file); " if mode == "jev-multi" else ""
        tokens = s['total_tokens'] if s['total_tokens'] is not None else 'not reported'
        token_note = f" ({s['tokens_routes']} of {sum(r['mode'] == mode and r['calls'] > 0 for r in records)} routes reported)" if mode != "keyword" else ""
        cost_note = f" ({s['cost_routes']} of {sum(r['mode'] == mode and r['calls'] > 0 for r in records)} routes reported)" if mode != "keyword" else ""
        average_cost = "not reported" if s['average_cost'] is None else f"{s['average_cost']:.6f}"
        total_cost = "not reported" if s['total_cost'] is None else f"{s['total_cost']:.6f}"
        print(f"{precision}median {s['median_seconds']:.3f}s; slowest {s['slowest_seconds']:.3f}s; median strategy share {s['median_strategy_share']:.1%}; hosted calls {s['hosted_calls']}; retries {s['retries']}; total tokens {tokens}{token_note}; average cost {average_cost}{cost_note}; total cost {total_cost}{cost_note}; estimated hook timeouts {s['timeouts']}; errors {s['errors']}")
    if repeat > 1:
        print(f"\ntime per task ({repeat} runs):")
        times = {}
        for r in records: times.setdefault((r["id"], r["mode"]), []).append(r["total_seconds"])
        for (ident, mode), seconds in times.items():
            print(f"- {ident} ({mode}): median {statistics.median(seconds):.3f}s; min {min(seconds):.3f}s; max {max(seconds):.3f}s")
    run_note = lambda r: f" run {r['run']}" if repeat > 1 else ""
    misses = [r for r in records if not r["file_hit"]]
    if misses:
        print("\nmisses:")
        for r in misses: print(f"- {r['id']} ({r['mode']}){run_note(r)}: {r['paths'] or r['search_roots']}")
    errors = [r for r in records if r["error"]]
    if errors:
        print("errors:")
        for r in errors: print(f"- {r['id']} ({r['mode']}){run_note(r)}: {r['error']}")
    if compare is not None:
        print("\ncomparison:")
        for mode, now in summaries.items():
            old = compare.get("modes", {}).get(mode)
            if old is not None:
                print(f"{mode}:")
                for key, value in now.items():
                    print(f"- {key}: {_compare_value(key, old.get(key))} -> {_compare_value(key, value)}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="git-gps bench")
    parser.add_argument("repository")
    parser.add_argument("tasks_file")
    parser.add_argument("--modes", default="keyword,jev,jev-multi")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--out")
    parser.add_argument("--compare")
    args = parser.parse_args(argv)
    modes = args.modes.split(",")
    allowed = ("keyword", "jev", "jev-multi")
    if not modes or any(m not in allowed for m in modes) or len(set(modes)) != len(modes): parser.error("--modes must be a comma-separated subset of keyword,jev,jev-multi")
    if args.repeat < 1: parser.error("--repeat must be at least 1")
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
        if not isinstance(compared.get("modes"), dict):
            print("git-gps: comparison file modes must be an object", file=sys.stderr); return 1
        if any(not isinstance(summary, dict) for summary in compared["modes"].values()):
            print("git-gps: each comparison mode summary must be an object", file=sys.stderr); return 1
    repo_commit = _git(args.repository)
    if data.get("commit") and data["commit"] != repo_commit: print(f"warning: task file commit {data['commit']} differs from repository HEAD {repo_commit}")
    started_at = datetime.now(timezone.utc).isoformat()
    gitgps_commit = _git(Path(__file__).resolve().parent) or "unknown"
    current = {"repository": data.get("repository"), "tasks_sha256": hashlib.sha256(Path(args.tasks_file).read_bytes()).hexdigest(),
               "routers_sha256": _hash_routers(args.repository), "jev_model": os.environ.get("JEV_MODEL", jev.DEFAULT_MODEL), "repeat": args.repeat}
    if compared is not None:
        compared.setdefault("repeat", 1)  # results saved before --repeat existed
        for key, value in current.items():
            if compared.get(key) != value: print(f"warning: {key} differs: {compared.get(key)} -> {value}")
    if any(m != "keyword" for m in modes) and not openrouter_api_key():
        print("Jev modes skipped: no OpenRouter API key available.")
        modes = [m for m in modes if m == "keyword"]
    if not modes:
        print("git-gps: no benchmark modes left to run", file=sys.stderr); return 1
    records = [_record(args.repository, item, mode, run) for run in range(1, args.repeat + 1) for item in data["tasks"] for mode in modes]
    summaries = {mode: _summary(records, mode) for mode in modes}
    _print_report(args.repository, args.tasks_file, records, summaries, compared, gitgps_commit, args.repeat)
    if args.out:
        payload = {"version": 1, **current, "tasks_file": str(args.tasks_file), "task_ids": [x["id"] for x in data["tasks"]],
                   "gitgps_commit": gitgps_commit, "repository_commit": repo_commit,
                   "started_at": started_at, "modes": summaries, "records": records}
        Path(args.out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0
