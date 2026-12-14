# Test map

Checked commit: `562f4a60b1b1048a9142f46e7349a4221c8a75de`
Files: `tests/`

`test_codex_hook.py` mocks subprocess calls (no hosted service), verifies event validation, root discovery and routing argv/timeouts, bootstrap instruction text/no nested process or writes, fail-open and secret filtering, response path validation/bounds, Codex config, and Claude sharing/event fields (`tests/test_codex_hook.py:1-3,45-71,92-111,125-227,229-297`). `test_bootstrap.py` covers deterministic inspection, ignored/secret/binary/symlink/generated exclusions, bounded excerpts, invalid router handling and init no-network/no-write behavior (`tests/test_bootstrap.py:24-135`).

Other test files: `test_parser.py` parses supported sections and rejects malformed entries; `test_router.py` covers root document reads/errors; `test_engine.py` covers recursive single routing, traces and strategy integration (`tests/test_engine.py:31-134`); `test_multi.py` covers multi-selection, route IDs, traversal, fallbacks/budgets and CLI JSON/trace (`tests/test_multi.py:45-454`); `test_cli.py` covers inspect and route CLI commands (`tests/test_cli.py:16-100`); `test_decision.py` covers keyword selection; `test_jev.py` covers Jev transport/response handling; `test_laya.py` covers Laya transport/response handling. `tests/conftest.py` blocks unmocked model/network calls in every test (`tests/conftest.py:1-14`). Additional concrete declarations: `tests/test_parser.py:14-70`, `tests/test_router.py:10-35`, `tests/test_bootstrap.py:24-135`.

Concrete targeted validation command for hook changes: `python -m pytest tests/test_codex_hook.py`; bootstrap changes: `python -m pytest tests/test_bootstrap.py`; routing/parser changes: `python -m pytest tests/test_parser.py tests/test_router.py tests/test_engine.py tests/test_multi.py`. The repository README documents the full command `python -m pytest` (`README.md:154-159`).

Not inspected: test execution results; no tests were run during mapping.
