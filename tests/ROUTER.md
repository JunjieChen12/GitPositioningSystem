# Router

## Purpose
Automated tests for Git Positioning System, run with python -m pytest. Hosted calls are always mocked.

## Directories

## Important Files
- conftest.py — shared fixtures that make any unmocked hosted request fail
- test_parser.py — parsing ROUTER.md text into directory and file entries
- test_router.py — reading and validating a repository's root router
- test_engine.py — recursive routing through nested ROUTER.md files
- test_decision.py — keyword-based selection of a route entry
- test_multi.py — choosing several routes at once
- test_laya.py — the local Laya routing strategy
- test_jev.py — hosted Jev routing through OpenRouter
- test_api_key.py — finding and using the OpenRouter API key
- test_cli.py — the command-line interface
- test_bootstrap.py — deterministic bootstrap inspection of a repository
- test_staleness.py — detecting stale routers
- test_refresh.py — the background router refresh
- test_install_hooks.py — installing and removing user-level hooks
- test_codex_hook.py — the Codex and Claude Code prompt hook
- test_hook_wheelchair.py — the hook's wheelchair prompt rules, including router requests
- test_benchmark.py — task-file benchmark validation, accounting, comparison, and CLI results
