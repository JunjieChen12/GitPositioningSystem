# Test map

Checked commit: `09238d0f63f374b13cb5a1a541a05acd7e08c9e4`
Files: `tests/`

The autouse fixture redirects HOME to a temporary location and replaces Jev/Laya network calls with failures; hosted tests must explicitly mock requests (`tests/conftest.py:8-20`). Parser and engine tests use temporary router trees to cover parsing and route outcomes (`tests/test_parser.py:14-70`, `tests/test_engine.py:17-292`). Jev tests mock `urlopen` and cover payload/model configuration, API key errors, malformed responses, transport errors, and metadata including usage (`tests/test_jev.py:33-215`).

CLI tests cover route choices, per-level call counts, trace formatting, `missing_router`, and errors (`tests/test_cli.py:230-290`). Multi-route tests use a mocked hosted fixture with model and usage fields, and cover relevance ranking, traversal metadata, branch stops (including `missing_router`), trace, JSON, depth and node-budget behavior (`tests/test_multi.py:15-454`). Benchmark tests (`tests/test_benchmark.py`) cover task validation, `file_hit`/`area_hit`/`precision` scoring, usage totals, retries, repeats, and `--compare`.

Other tests cover router refresh/staleness, bootstrap, hook installation, Codex/Claude hook behavior, and wheelchair prompt rules; see `tests/ROUTER.md`. Full-suite command in `tests/ROUTER.md` is `python -m pytest`. No tests were run during mapping.

Not inspected: test execution results, full contents of `test_parser.py`, `test_router.py`, `test_bootstrap.py`, `test_staleness.py`, `test_refresh.py`, `test_install_hooks.py`, `test_api_key.py`, `test_laya.py`, or external benchmark data.
