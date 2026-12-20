# Test map

Checked commit: `daa63af3e6a89f9d7ef0eae84e058861a310eaa8`
Files: `tests/`

The autouse fixture redirects HOME to a temporary location and replaces Jev/Laya network calls with failures; hosted tests must explicitly mock requests (`tests/conftest.py:8-20`). Parser and engine tests use temporary router trees to cover parsing and route outcomes (`tests/test_parser.py:14-70`, `tests/test_engine.py:17-77`). Jev tests mock `urlopen` and cover payload/model configuration, API key errors, malformed responses, transport errors, and metadata including usage (`tests/test_jev.py:33-57,69-113,115-180,182-212`).

CLI tests cover route choices, per-level call counts, trace formatting and errors (`tests/test_cli.py:100-216,242-271`). Multi-route tests use a mocked hosted fixture with model and usage fields, and cover relevance ranking, traversal metadata, trace, JSON, depth and node-budget behavior (`tests/test_multi.py:15-45,200-221,357-378,429-448`). Expected selections are examples in unit tests; they do not form a task-labeled benchmark corpus.

Other tests cover router refresh/staleness, bootstrap and hook installation; see individual test files. Full-suite command in README is `python -m pytest` (`README.md:173-179`). No tests were run during mapping.

Not inspected: test execution results or external benchmark data.
