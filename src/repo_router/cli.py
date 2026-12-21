"""Command-line interface for git-gps."""

import argparse
import json
import sys

from repo_router import bootstrap
from repo_router.bootstrap import BootstrapError, bootstrap_repository
from repo_router.decision import KeywordRoutingStrategy
from repo_router.engine import RouteStatus, route_repository, route_repository_multi
from repo_router.jev import JevError, JevRoutingStrategy
from repo_router.laya import LayaError, LayaRoutingStrategy
from repo_router.router import RouterError, read_root_router
from repo_router.staleness import StalenessError, check_staleness
from repo_router.refresh import refresh_routers
from repo_router.install_hooks import install_hooks


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def _probability(value: str) -> float:
    parsed = float(value)
    if not 0 <= parsed <= 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return parsed


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv
    if raw_argv and raw_argv[0] == "hook":
        from repo_router.hook import main as hook_main
        try:
            return hook_main(raw_argv[1:])
        except Exception:
            return 0

    parser = argparse.ArgumentParser(prog="git-gps")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Inspect repository for coding-agent router creation")
    init.add_argument("repository", nargs="?", default=".")
    init.add_argument("--dry-run", action="store_true", help="Compatibility alias: init always inspects without writes")
    init.add_argument("--json", action="store_true", help="Print a machine-readable bootstrap request")
    stale = commands.add_parser("stale", help="Check router entries for stale paths")
    stale.add_argument("repository", help="Repository directory to check")
    stale.add_argument("--json", action="store_true", help="Print machine-readable findings")
    refresh = commands.add_parser("refresh-routers", help="Refresh stale repository routers in the background")
    refresh.add_argument("repository", help="Repository directory to check")
    refresh.add_argument("--host", choices=("claude", "codex"), required=True)
    hook = commands.add_parser("hook", help="Route an agent prompt hook event")
    hook.add_argument("hook_args", nargs=argparse.REMAINDER)
    install = commands.add_parser("install-hooks", help="Install or remove user-level Git GPS hooks")
    install.add_argument("--host", choices=("claude", "codex", "all"), default="all")
    install.add_argument("--claude-dir", action="append", default=[])
    install.add_argument("--codex-dir", action="append", default=[])
    install.add_argument("--uninstall", action="store_true")
    inspect = commands.add_parser("inspect", help="Print the root ROUTER.md")
    inspect.add_argument("repository", help="Repository directory to inspect")
    route = commands.add_parser("route", help="Find a relevant file for a task")
    route.add_argument("repository", help="Repository directory to route through")
    route.add_argument("task", help="Natural-language task")
    route.add_argument(
        "--strategy",
        choices=("keyword", "laya", "jev"),
        default=None,
        help="Routing strategy (default: keyword; jev with --multi)",
    )
    route.add_argument("--trace", action="store_true", help="Print each routing decision")
    route.add_argument("--json", action="store_true", help="Print machine-readable results (suppresses --trace)")
    route.add_argument("--multi", action="store_true", help="Find multiple relevant paths (selects Jev by default)")
    route.add_argument("--top-k", type=_positive_int, default=3, help="Maximum choices per router (default: 3)")
    route.add_argument("--threshold", type=_probability, help="Minimum route probability")
    route.add_argument("--max-nodes", type=_positive_int, default=20, help="Multi-route node budget (default: 20)")
    route.add_argument("--max-depth", type=int, default=10, help="Maximum directory transitions (default: 10)")
    bench = commands.add_parser("bench", help="Benchmark routing against a task file")
    bench.add_argument("repository")
    bench.add_argument("tasks_file")
    bench.add_argument("--modes", default="keyword,jev,jev-multi")
    bench.add_argument("--repeat", type=int, default=1, help="Run every task this many times (default: 1)")
    bench.add_argument("--out")
    bench.add_argument("--compare")
    args = parser.parse_args(raw_argv)
    if args.command == "bench":
        from repo_router.benchmark import main as benchmark_main
        return benchmark_main([args.repository, args.tasks_file, "--modes", args.modes, "--repeat", str(args.repeat)]
                              + (["--out", args.out] if args.out else [])
                              + (["--compare", args.compare] if args.compare else []))
    if args.command == "route":
        if args.strategy is None:
            args.strategy = "jev" if args.multi else "keyword"
        if args.multi and args.strategy != "jev":
            parser.error("--multi requires --strategy jev")
        if args.max_depth < 0:
            parser.error("--max-depth must be non-negative")

    if args.command == "init":
        try:
            result = bootstrap_repository(args.repository)
        except BootstrapError as exc:
            print(f"git-gps: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(result))
        elif result["status"] == "router_exists":
            print("Existing root ROUTER.md is usable; no bootstrap required.")
        else:
            print("Router required. The coding agent must inspect source files and create ROUTER.md.")
            print("Repository root: " + result["repository_root"])
            print("Suggested directories:")
            for path in result["suggested_directories"]:
                print(f"- {path}")
            print("Files to inspect:")
            for path in result["files_to_inspect"]:
                print(f"- {path}")
    elif args.command == "stale":
        try:
            root = bootstrap.find_repository_root(args.repository)
            result = check_staleness(root)
        except (BootstrapError, StalenessError) as exc:
            print(f"git-gps: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(result))
        elif not result["missing"] and not result["new"]:
            print("Routers are up to date.")
        else:
            for item in result["missing"]:
                print(f"missing: {item['router']} -> {item['entry']}")
            for path in result["new"]:
                print(f"new: {path}")
    elif args.command == "refresh-routers":
        try:
            return refresh_routers(args.repository, args.host)
        except (BootstrapError, StalenessError) as exc:
            print(f"git-gps: {exc}", file=sys.stderr)
            return 1
    elif args.command == "install-hooks":
        return install_hooks(args.host, args.claude_dir, args.codex_dir, args.uninstall)
    elif args.command == "inspect":
        try:
            sys.stdout.write(read_root_router(args.repository))
        except RouterError as exc:
            print(f"git-gps: {exc}", file=sys.stderr)
            return 1
    elif args.command == "route":
        if args.strategy == "keyword":
            strategy = KeywordRoutingStrategy()
        elif args.strategy == "laya":
            strategy = LayaRoutingStrategy()
        else:
            strategy = JevRoutingStrategy()
        try:
            if args.multi:
                result = route_repository_multi(
                    args.repository, args.task, strategy, top_k=args.top_k,
                    threshold=args.threshold, max_nodes=args.max_nodes, max_depth=args.max_depth,
                )
            else:
                result = route_repository(args.repository, args.task, strategy, max_depth=args.max_depth)
        except (RouterError, LayaError, JevError) as exc:
            print(f"git-gps: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({
                "status": result.status.value,
                "relevant_paths": result.paths if args.multi else ([result.path] if result.path else []),
                "search_roots": result.search_roots if args.multi else [result.search_root],
            }))
            return 0
        if args.trace:
            print("route trace:")
            for step in result.trace:
                metadata = step.metadata or {}
                label = step.selected_path or f"({metadata.get('status', 'no match')})"
                probability = metadata.get("probability") if args.multi else None
                suffix = f" ({probability:g})" if probability is not None else ""
                print(f"{step.current_directory} -> {label}{suffix}")
            print()
        print(f"status: {result.status.value}")
        if args.multi:
            print("relevant paths:")
            for path in result.paths:
                print(f"- {path}")
            if result.search_roots:
                print("search roots:")
                for directory in result.search_roots:
                    print(f"- {directory}")
            return 0
        if result.status == RouteStatus.FOUND:
            print(f"path: {result.path}")
        print(f"search_root: {result.search_root}")
    return 0
