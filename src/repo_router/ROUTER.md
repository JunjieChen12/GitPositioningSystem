# Router

## Purpose
Contains the core Git Positioning System implementation.

## Directories

## Important Files
- __init__.py — marks the package for reading repository router documents
- __main__.py — runs the command-line interface with python -m
- cli.py — handles command-line arguments including install-hooks, deterministic bootstrap inspection, router staleness checks, background router refresh, hook events, and keyword, Jev, or Laya routing
- install_hooks.py — installs or removes idempotent Claude and Codex user-level Git GPS hooks with backups
- hook.py — routes Claude Code and Codex prompt events, applies wheelchair prompt rules, and checks user-level and repository hook registrations
- bootstrap.py — provides deterministic safe repository inspection requests for coding-agent bootstrap
- staleness.py — detects stale routers locally: listed paths that no longer exist and new paths at routed levels since the last snapshot
- refresh.py — runs the background router fixer through the Claude Code or Codex CLI with a lock and run memory
- engine.py — traverses ROUTER.md and AGENTS.md table routers and offers unlisted files and folders
- decision.py — defines the RoutingStrategy interface and keyword-based routing
- laya.py — implements LayaRoutingStrategy and communicates with the local Laya /v1/systemone API
- jev.py — implements JevRoutingStrategy through OpenRouter's Decisions API
- route_ids.py — creates shared semantic route choice IDs from entry paths
- benchmark.py — runs task-file routing benchmarks, scores results, and writes comparable reports
- parser.py — parses ROUTER.md and AGENTS.md tables into directory and file entries
- router.py — reads and validates ROUTER.md and AGENTS.md table routers from the filesystem
