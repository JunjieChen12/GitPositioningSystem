"""Tests for the offline benchmark runner."""

import contextlib
import io
import json
import tempfile
import time
import unittest
from http.client import RemoteDisconnected
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest

from repo_router import benchmark
from repo_router.cli import main as cli_main


def write_router(directory, directories=(), files=()):
    directory.mkdir(parents=True, exist_ok=True)
    contents = "## Directories\n"
    contents += "".join(f"- {name} — directory\n" for name in directories)
    contents += "\n## Important Files\n"
    contents += "".join(f"- {name} — file\n" for name in files)
    (directory / "ROUTER.md").write_text(contents, encoding="utf-8")
    for name in files:
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    for name in directories:
        (directory / name.rstrip("/")).mkdir(parents=True, exist_ok=True)


def write_tasks(path, tasks, repository="demo", commit=None):
    data = {"repository": repository, "tasks": tasks}
    if commit is not None:
        data["commit"] = commit
    path.write_text(json.dumps(data), encoding="utf-8")


def found_result(path, search_root="."):
    return SimpleNamespace(
        path=path,
        search_root=search_root,
        status=SimpleNamespace(value="found"),
    )


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        write_router(self.root, files=("src/thing.py",))
        self.tasks = self.root / "tasks.json"
        write_tasks(self.tasks, [
            {"id": "one", "task": "find thing", "expected": ["src/thing.py"]},
            {"id": "two", "task": "find the module", "expected": ["src/thing.py"]},
        ])

    def test_multi_jev_failure_without_file_reports_missing_precision(self):
        repo = self.root / "failure-repo"
        write_router(repo, files=("src/thing.py",))
        tasks = self.root / "failure-tasks.json"
        write_tasks(tasks, [{"id": "failure", "task": "find thing", "expected": ["src/thing.py"]}])
        output = self.root / "failure-results.json"

        class FakeJev:
            def decide_many(self, task, entries, top_k=None, threshold=None):
                raise RuntimeError("network down")

        stdout = io.StringIO()
        with patch.object(benchmark, "JevRoutingStrategy", FakeJev), \
                patch.object(benchmark, "openrouter_api_key", return_value="test-key"), \
                contextlib.redirect_stdout(stdout):
            code = benchmark.main([str(repo), str(tasks), "--modes", "jev-multi", "--out", str(output)])

        self.assertEqual(code, 0)
        self.assertIn("average precision not reported (0 of 1 routes returned a file)", stdout.getvalue())
        self.assertIn("network down", stdout.getvalue())
        self.assertTrue(output.is_file())

    def test_multi_jev_usage_is_counted_once_per_hosted_call_end_to_end(self):
        repo = self.root / "multi-repo"
        write_router(repo, directories=("a/", "b/", "empty/"))
        write_router(repo / "a", files=("x.py", "extra.py"))
        write_router(repo / "b", files=("y.py", "extra.py"))
        write_router(repo / "empty")
        tasks = self.root / "multi-tasks.json"
        write_tasks(tasks, [{"id": "multi", "task": "find the files", "expected": ["a/x.py"]}])
        output = self.root / "multi-results.json"

        class FakeJev:
            instances = []

            def __init__(self):
                self.invocations = []
                self.metadata = None
                self.__class__.instances.append(self)

            def decide(self, task, entries):
                self.invocations.append((task, list(entries)))
                self.metadata = {"usage": {"prompt_tokens": 10, "completion_tokens": 2, "cost": 0.001}}
                return entries[0] if entries else None

            def decide_many(self, task, entries, top_k=None, threshold=None):
                entries = list(entries)
                self.invocations.append((task, entries, top_k, threshold))
                self.metadata = {"usage": {"prompt_tokens": 10, "completion_tokens": 2, "cost": 0.001}}
                return entries

            def decision_metadata(self):
                return self.metadata

        captured = []
        real_route = benchmark.route_repository_multi

        def capture_route(*args, **kwargs):
            result = real_route(*args, **kwargs)
            captured.append(result)
            return result

        FakeJev.instances.clear()
        with patch.object(benchmark, "JevRoutingStrategy", FakeJev), \
                patch.object(benchmark, "openrouter_api_key", return_value="test-key"), \
                patch.object(benchmark, "route_repository_multi", side_effect=capture_route), \
                contextlib.redirect_stdout(io.StringIO()):
            code = benchmark.main([str(repo), str(tasks), "--modes", "jev-multi", "--out", str(output)])

        self.assertEqual(code, 0)
        self.assertEqual(len(FakeJev.instances), 1)
        fake_calls = FakeJev.instances[0].invocations
        hosted_invocations = [call for call in fake_calls if call[1]]
        self.assertEqual(len(fake_calls), 4)
        self.assertEqual(len(hosted_invocations), 3)
        self.assertTrue(all(call[2:] == (4, 0.5) for call in hosted_invocations))
        trace_metadata_steps = [step for step in captured[0].trace if step.metadata]
        self.assertEqual(len(trace_metadata_steps), 8)
        self.assertGreater(len(trace_metadata_steps), len(hosted_invocations))

        record = json.loads(output.read_text(encoding="utf-8"))["records"][0]
        self.assertEqual(record["calls"], len(hosted_invocations))
        self.assertEqual(record["input_tokens"], 10 * len(hosted_invocations))
        self.assertEqual(record["output_tokens"], 2 * len(hosted_invocations))
        self.assertEqual(record["total_tokens"], 12 * len(hosted_invocations))
        self.assertEqual(record["cost"], pytest.approx(0.001 * len(hosted_invocations)))
        self.assertEqual(record["paths"], ["a/x.py", "a/extra.py", "b/y.py", "b/extra.py"])

    def _single_jev_run(self, missing_usage_call=None):
        repo = self.root / "single-repo"
        write_router(repo, directories=("pkg/",))
        write_router(repo / "pkg", files=("thing.py", "extra.py"))
        tasks = self.root / "single-tasks.json"
        write_tasks(tasks, [{"id": "single", "task": "find the thing", "expected": ["pkg/thing.py"]}])
        output = self.root / "single-results.json"

        class FakeJev:
            instances = []

            def __init__(self):
                self.calls = 0
                self.metadata = None
                self.__class__.instances.append(self)

            def decide(self, task, entries):
                self.calls += 1
                if self.calls == missing_usage_call:
                    self.metadata = {"model": "mock/jev"}
                else:
                    self.metadata = {"usage": {"input_tokens": 10, "output_tokens": 2, "cost": 0.001}}
                return entries[0] if entries else None

            def decide_many(self, task, entries, top_k=None, threshold=None):
                raise AssertionError("single mode must call decide")

            def decision_metadata(self):
                return self.metadata

        FakeJev.instances.clear()
        with patch.object(benchmark, "JevRoutingStrategy", FakeJev), \
                patch.object(benchmark, "openrouter_api_key", return_value="test-key"), \
                contextlib.redirect_stdout(io.StringIO()):
            code = benchmark.main([str(repo), str(tasks), "--modes", "jev", "--out", str(output)])
        return code, FakeJev.instances, json.loads(output.read_text(encoding="utf-8"))["records"][0]

    def test_single_jev_sums_usage_per_call_end_to_end(self):
        code, instances, record = self._single_jev_run()
        self.assertEqual(code, 0)
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].calls, 2)
        self.assertEqual(record["status"], "found")
        self.assertEqual(record["paths"], ["pkg/thing.py"])
        self.assertEqual(record["calls"], 2)
        self.assertEqual(record["input_tokens"], 20)
        self.assertEqual(record["output_tokens"], 4)
        self.assertEqual(record["total_tokens"], 24)
        self.assertEqual(record["cost"], pytest.approx(0.002))

    def test_single_jev_missing_usage_makes_usage_totals_null(self):
        code, instances, record = self._single_jev_run(missing_usage_call=2)
        self.assertEqual(code, 0)
        self.assertEqual(instances[0].calls, 2)
        self.assertEqual(record["calls"], 2)
        self.assertIsNone(record["input_tokens"])
        self.assertIsNone(record["output_tokens"])
        self.assertIsNone(record["total_tokens"])
        self.assertIsNone(record["cost"])

    def test_raising_call_is_timed_recorded_and_next_task_continues(self):
        repo = self.root / "raising-repo"
        write_router(repo, directories=("pkg/",))
        write_router(repo / "pkg", files=("thing.py",))
        tasks = self.root / "raising-tasks.json"
        write_tasks(tasks, [
            {"id": "raises", "task": "first task", "expected": ["pkg/thing.py"]},
            {"id": "continues", "task": "next task", "expected": ["pkg/thing.py"]},
        ])
        output = self.root / "raising-results.json"

        class HostedFailure(Exception):
            pass

        class FakeJev:
            instances = []

            def __init__(self):
                self.calls = 0
                self.raise_on_second = not self.__class__.instances
                self.metadata = None
                self.__class__.instances.append(self)

            def decide(self, task, entries):
                self.calls += 1
                if self.raise_on_second and self.calls == 2:
                    time.sleep(0.02)
                    raise HostedFailure("deliberate failure")
                self.metadata = {"usage": {"input_tokens": 10, "output_tokens": 2, "cost": 0.001}}
                return entries[0] if entries else None

            def decide_many(self, task, entries, top_k=None, threshold=None):
                raise AssertionError("single mode must call decide")

            def decision_metadata(self):
                return self.metadata

        FakeJev.instances.clear()
        with patch.object(benchmark, "JevRoutingStrategy", FakeJev), \
                patch.object(benchmark, "openrouter_api_key", return_value="test-key"), \
                contextlib.redirect_stdout(io.StringIO()):
            code = benchmark.main([str(repo), str(tasks), "--modes", "jev", "--out", str(output)])

        self.assertEqual(code, 0)
        records = json.loads(output.read_text(encoding="utf-8"))["records"]
        self.assertEqual(len(records), 2)
        failed, continued = records
        self.assertIn("HostedFailure", failed["error"])
        self.assertEqual(failed["status"], "error")
        self.assertFalse(failed["file_hit"])
        self.assertEqual(failed["calls"], 2)
        self.assertGreaterEqual(failed["strategy_seconds"], 0.02)
        self.assertIsNone(failed["input_tokens"])
        self.assertIsNone(failed["output_tokens"])
        self.assertIsNone(failed["total_tokens"])
        self.assertIsNone(failed["cost"])
        self.assertEqual(continued["id"], "continues")
        self.assertIsNone(continued["error"])
        self.assertEqual(continued["status"], "found")
        self.assertEqual(continued["calls"], 2)
        self.assertEqual(continued["input_tokens"], 20)
        self.assertEqual(continued["total_tokens"], 24)

    def test_precision_uses_paths_not_search_roots_and_area_still_uses_roots(self):
        multi_result = SimpleNamespace(
            paths=["a/x.py", "b/y.py"],
            search_roots=["a/x.py"],
            status=SimpleNamespace(value="found"),
        )
        empty_paths_result = SimpleNamespace(
            paths=[],
            search_roots=["a"],
            status=SimpleNamespace(value="found"),
        )
        item = {"id": "precision", "task": "find x", "expected": ["a/x.py"]}
        with patch.object(benchmark, "JevRoutingStrategy", return_value=object()), \
                patch.object(benchmark, "route_repository_multi", return_value=multi_result):
            record = benchmark._record(self.root, item, "jev-multi")
        self.assertEqual(record["paths"], ["a/x.py", "b/y.py"])
        self.assertEqual(record["precision"], 0.5)
        self.assertTrue(record["file_hit"])
        self.assertTrue(record["area_hit"])

        with patch.object(benchmark, "JevRoutingStrategy", return_value=object()), \
                patch.object(benchmark, "route_repository_multi", return_value=empty_paths_result):
            record = benchmark._record(self.root, item, "jev-multi")
        self.assertEqual(record["paths"], [])
        self.assertIsNone(record["precision"])
        self.assertFalse(record["file_hit"])
        self.assertTrue(record["area_hit"])

    def test_compare_warns_before_first_route_and_prints_deltas(self):
        compare = self.root / "earlier.json"
        compare.write_text(json.dumps({
            "version": 1,
            "repository": "different-repository",
            "tasks_sha256": "different-tasks",
            "routers_sha256": "different-routers",
            "jev_model": "different-model",
            "modes": {"keyword": {"tasks": 2}},
        }), encoding="utf-8")
        stdout = io.StringIO()
        route_positions = []

        def route(repo, task, strategy):
            route_positions.append(len(stdout.getvalue()))
            return found_result("src/thing.py")

        with patch.dict("os.environ", {"JEV_MODEL": "current-model"}), \
                patch.object(benchmark, "route_repository", side_effect=route), \
                patch.object(benchmark, "route_repository_multi") as multi_route, \
                contextlib.redirect_stdout(stdout):
            code = benchmark.main([
                str(self.root), str(self.tasks), "--modes", "keyword", "--compare", str(compare),
            ])

        self.assertEqual(code, 0)
        self.assertEqual(len(route_positions), 2)
        multi_route.assert_not_called()
        output = stdout.getvalue()
        warnings = [
            "warning: repository differs:",
            "warning: tasks_sha256 differs:",
            "warning: routers_sha256 differs:",
            "warning: jev_model differs:",
        ]
        for warning in warnings:
            self.assertIn(warning, output)
            self.assertIn(warning, output[:route_positions[0]])
        self.assertIn("comparison:\nkeyword:", output)
        self.assertIn("- file_hit_pct: not reported -> 100.0%", output)
        self.assertIn(" -> ", output)

    def test_compare_missing_summary_key_prints_not_reported(self):
        compare = self.root / "partial-earlier.json"
        compare.write_text(json.dumps({
            "version": 1,
            "repository": "demo",
            "tasks_sha256": "same",
            "routers_sha256": "same",
            "jev_model": "same",
            "modes": {"keyword": {"tasks": 2}},
        }), encoding="utf-8")
        stdout = io.StringIO()
        with patch.object(benchmark, "route_repository", return_value=found_result("src/thing.py")), \
                contextlib.redirect_stdout(stdout):
            code = benchmark.main([
                str(self.root), str(self.tasks), "--modes", "keyword", "--compare", str(compare),
            ])
        self.assertEqual(code, 0)
        self.assertIn("- file_hit_pct: not reported -> 100.0%", stdout.getvalue())
        self.assertIn("- total_tokens: not reported -> 0", stdout.getvalue())

    def test_compare_modes_must_be_object_before_routes(self):
        compare = self.root / "bad-modes.json"
        compare.write_text(json.dumps({"version": 1, "modes": []}), encoding="utf-8")
        error = io.StringIO()
        with patch.object(benchmark, "route_repository") as route, \
                patch.object(benchmark, "route_repository_multi") as multi_route, \
                contextlib.redirect_stderr(error):
            code = benchmark.main([
                str(self.root), str(self.tasks), "--modes", "keyword", "--compare", str(compare),
            ])
        self.assertEqual(code, 1)
        self.assertIn("git-gps: comparison file modes must be an object", error.getvalue())
        route.assert_not_called()
        multi_route.assert_not_called()

    def test_results_file_has_exact_spec_keys_and_record_fields(self):
        output = self.root / "results.json"
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = benchmark.main([
                str(self.root), str(self.tasks), "--modes", "keyword", "--out", str(output),
            ])
        self.assertEqual(code, 0)
        self.assertIn("hosted calls 0", stdout.getvalue())
        self.assertIn("total tokens 0", stdout.getvalue())
        self.assertNotIn("routes reported", stdout.getvalue())
        payload = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(set(payload), {
            "version", "repository", "tasks_file", "tasks_sha256", "task_ids", "routers_sha256",
            "jev_model", "repeat", "gitgps_commit", "repository_commit", "started_at", "modes", "records",
        })
        self.assertEqual(payload["version"], 1)
        self.assertEqual(payload["task_ids"], ["one", "two"])
        record_fields = {
            "id", "mode", "run", "retries", "status", "paths", "search_roots", "total_seconds", "strategy_seconds",
            "calls", "input_tokens", "output_tokens", "total_tokens", "cost", "file_hit", "area_hit",
            "precision", "hook_timeout", "error",
        }
        self.assertEqual(len(payload["records"]), 2)
        for record in payload["records"]:
            self.assertEqual(set(record), record_fields)
            self.assertEqual(record["mode"], "keyword")
            self.assertEqual(record["calls"], 0)
            self.assertEqual(record["input_tokens"], 0)
            self.assertEqual(record["output_tokens"], 0)
            self.assertEqual(record["total_tokens"], 0)
            self.assertEqual(record["cost"], 0)

    def test_commit_mismatch_warns_once_and_continues(self):
        tasks = self.root / "commit-tasks.json"
        write_tasks(tasks, [{"id": "commit", "task": "find thing", "expected": ["src/thing.py"]}], commit="old-head")
        stdout = io.StringIO()
        with patch.object(benchmark, "_git", return_value="current-head"), \
                contextlib.redirect_stdout(stdout):
            code = benchmark.main([str(self.root), str(tasks), "--modes", "keyword"])
        lines = stdout.getvalue().splitlines()
        warning_lines = [line for line in lines if line.startswith("warning:")]
        self.assertEqual(code, 0)
        self.assertEqual(warning_lines, ["warning: task file commit old-head differs from repository HEAD current-head"])
        self.assertIn("keyword: 1 tasks", stdout.getvalue())

    def test_jev_modes_skipped_without_key(self):
        tasks = self.root / "key-tasks.json"
        write_tasks(tasks, [{"id": "key", "task": "find thing", "expected": ["src/thing.py"]}])
        stdout = io.StringIO()
        with patch.object(benchmark, "openrouter_api_key", return_value=None), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(benchmark.main([str(self.root), str(tasks)]), 0)
            self.assertEqual(benchmark.main([str(self.root), str(tasks), "--modes", "jev,jev-multi"]), 1)
        output = stdout.getvalue()
        self.assertIn("Jev modes skipped", output)
        self.assertIn("keyword: 1 tasks", output)
        self.assertNotIn("jev:", output)

    def run_jev(self, failures, *options):
        """Run jev over both tasks with transport failures raised before any success."""
        answer = json.dumps({
            "answers": {"route": {"choice": "src_thing"}},
            "usage": {"input_tokens": 5, "output_tokens": 1, "cost": 0.5},
        }).encode()
        pending = list(failures)
        requests = []

        def urlopen(request, timeout):
            requests.append(request)
            if pending:
                raise pending.pop(0)
            return io.BytesIO(answer)

        output = self.root / "jev-results.json"
        stdout = io.StringIO()
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}), \
                patch("repo_router.jev.urlopen", urlopen), \
                patch("repo_router.jev.entries_by_semantic_id",
                      lambda entries: {"src_thing": list(entries)[0]}), \
                patch.object(benchmark, "RETRY_WAIT_SECONDS", 0.2), \
                contextlib.redirect_stdout(stdout):
            code = benchmark.main([
                str(self.root), str(self.tasks), "--modes", "jev", "--out", str(output), *options])
        self.assertEqual(code, 0)
        return json.loads(output.read_text(encoding="utf-8")), stdout.getvalue(), len(requests)

    def http_error(self, code):
        return HTTPError("https://example.test", code, "failed", {}, io.BytesIO(b"details"))

    def test_temporary_failure_is_retried_once_and_left_out_of_times(self):
        for failure in (URLError("down"), RemoteDisconnected("closed"),
                        self.http_error(429), self.http_error(503)):
            with self.subTest(failure=failure):
                payload, report, requests = self.run_jev([failure])
                first, second = payload["records"]
                self.assertEqual((first["retries"], second["retries"], requests), (1, 0, 3))
                self.assertIsNone(first["error"])
                self.assertTrue(first["file_hit"])
                self.assertEqual((first["calls"], first["total_tokens"], first["cost"]), (1, 6, 0.5))
                self.assertLess(first["total_seconds"], 0.2)
                self.assertGreaterEqual(first["total_seconds"], first["strategy_seconds"])
                self.assertIn("hosted calls 2; retries 1;", report)

    def test_second_temporary_failure_is_an_error(self):
        payload, _, requests = self.run_jev([URLError("down"), URLError("still down")])
        first = payload["records"][0]
        self.assertEqual((first["retries"], first["calls"], requests), (1, 1, 3))
        self.assertIn("still down", first["error"])

    def test_rejected_request_is_not_retried(self):
        payload, _, requests = self.run_jev([self.http_error(401)])
        self.assertEqual((payload["records"][0]["retries"], requests), (0, 2))
        self.assertIn("HTTP 401", payload["records"][0]["error"])

    def test_repeat_runs_each_task_and_reports_times(self):
        payload, report, requests = self.run_jev([self.http_error(401)], "--repeat", "3")
        self.assertEqual(requests, 6)
        self.assertEqual([(r["id"], r["run"]) for r in payload["records"]],
                         [("one", 1), ("two", 1), ("one", 2), ("two", 2), ("one", 3), ("two", 3)])
        self.assertEqual((payload["repeat"], payload["modes"]["jev"]["tasks"],
                          payload["modes"]["jev"]["routes"]), (3, 2, 6))
        self.assertIn("jev: 2 tasks x 3 runs; file-hit 83.3%", report)
        seconds = sorted(r["total_seconds"] for r in payload["records"] if r["id"] == "one")
        self.assertIn("- one (jev): median {1:.3f}s; min {0:.3f}s; max {2:.3f}s".format(*seconds), report)
        self.assertIn("- one (jev) run 1: JevResponseError", report)

    def test_compare_treats_older_results_as_one_run(self):
        payload, _, _ = self.run_jev([])
        del payload["repeat"]
        earlier = self.root / "earlier.json"
        earlier.write_text(json.dumps(payload), encoding="utf-8")
        _, report, _ = self.run_jev([], "--compare", str(earlier))
        self.assertNotIn("warning: repeat", report)
        _, report, _ = self.run_jev([], "--compare", str(earlier), "--repeat", "2")
        self.assertIn("warning: repeat differs: 1 -> 2", report)

    def test_repeat_below_one_is_argument_error(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            cli_main(["bench", str(self.root), str(self.tasks), "--repeat", "0"])
        self.assertEqual(raised.exception.code, 2)

    def test_unknown_mode_is_argument_error(self):
        tasks = self.root / "mode-tasks.json"
        write_tasks(tasks, [{"id": "mode", "task": "find thing", "expected": ["src/thing.py"]}])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            benchmark.main([str(self.root), str(tasks), "--modes", "keyword,fast"])

    def test_validation_matrix_prevents_both_route_functions(self):
        invalid_cases = [
            (json.dumps({"tasks": []}), "git-gps: tasks: must be a non-empty list", True),
            (json.dumps({"tasks": [{"id": "bad-task", "task": "", "expected": ["src/thing.py"]}]}), "bad-task: task must be non-empty", False),
            (json.dumps({"tasks": [{"id": "bad-expected", "task": "ok", "expected": []}]}), "bad-expected: expected must contain", False),
            (json.dumps({"tasks": [{"id": "missing-path", "task": "ok", "expected": ["absent.py"]}]}), "missing-path: expected path is not a file", False),
            (json.dumps({"tasks": [{"id": "bad-relative", "task": "ok", "expected": ["../thing.py"]}]}), "bad-relative: expected path must be normalized", False),
            (json.dumps({"tasks": [{"id": "bad-absolute", "task": "ok", "expected": [str((self.root / "src/thing.py").resolve())]}]}), "bad-absolute: expected path must be normalized", False),
            (json.dumps({"tasks": [{"id": "duplicate", "task": "first", "expected": ["src/thing.py"]}, {"id": "duplicate", "task": "second", "expected": ["src/thing.py"]}]}), "duplicate: duplicate task id", False),
            ("{not-json", "git-gps: cannot read task file", True),
            ("[]", "git-gps: task file top level must be an object", True),
        ]
        for contents, problem, file_error in invalid_cases:
            with self.subTest(problem=problem):
                self.tasks.write_text(contents, encoding="utf-8")
                error = io.StringIO()
                with patch.object(benchmark, "route_repository") as route, \
                        patch.object(benchmark, "route_repository_multi") as multi_route, \
                        contextlib.redirect_stderr(error):
                    code = benchmark.main([
                        str(self.root), str(self.tasks), "--modes", "keyword",
                    ])
                self.assertEqual(code, 1)
                self.assertIn(problem, error.getvalue())
                if file_error:
                    self.assertIn("git-gps:", error.getvalue())
                else:
                    self.assertIn(problem.split(":", 1)[0], error.getvalue())
                route.assert_not_called()
                multi_route.assert_not_called()

        missing_tasks = self.root / "missing-tasks.json"
        error = io.StringIO()
        with patch.object(benchmark, "route_repository") as route, \
                patch.object(benchmark, "route_repository_multi") as multi_route, \
                contextlib.redirect_stderr(error):
            code = benchmark.main([
                str(self.root), str(missing_tasks), "--modes", "keyword",
            ])
        self.assertEqual(code, 1)
        self.assertIn("git-gps: cannot read task file", error.getvalue())
        route.assert_not_called()
        multi_route.assert_not_called()

    def test_task_validation_names_task_and_problem(self):
        raw = json.loads(self.tasks.read_text(encoding="utf-8"))
        raw["tasks"][1]["expected"] = ["absent"]
        self.tasks.write_text(json.dumps(raw), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "two: expected path is not a file"):
            benchmark._load_tasks(self.tasks, self.root)

    def test_scoring_excludes_repository_root(self):
        self.assertEqual(benchmark._score(["src/thing.py"], ["."], ["src/thing.py"]), (True, True))
        self.assertEqual(benchmark._score([], ["."], ["src/thing.py"]), (False, False))

    def test_usage_aliases_partial_usage_and_zero_hosted_calls(self):
        invocations = [
            {"hosted": True, "usage": {"prompt_tokens": 4, "completion_tokens": 2, "cost": 0.1}},
            {"hosted": True, "usage": {"input_tokens": 3, "output_tokens": 1, "cost": 0.2}},
        ]
        calls, inputs, outputs, total, cost = benchmark._usage(invocations)
        self.assertEqual((calls, inputs, outputs, total), (2, 7, 3, 10))
        self.assertEqual(cost, pytest.approx(0.3))
        self.assertEqual(benchmark._usage(invocations + [
            {"hosted": True, "usage": {"input_tokens": 1}},
        ]), (3, 8, None, None, None))
        self.assertEqual(benchmark._usage([{"hosted": False, "usage": None}]), (0, 0, 0, 0, 0))

    def test_shipped_gitgps_tasks_validate(self):
        repo = Path(__file__).resolve().parents[1]
        benchmark._load_tasks(repo / "benchmarks/tasks/gitgps.json", repo)

    def test_hash_routers_includes_agents_md_and_skips_external_symlinks(self):
        with tempfile.TemporaryDirectory() as outer:
            repo = Path(outer) / "repo"
            repo.mkdir()
            write_router(repo, files=("src/a.py",))
            base = benchmark._hash_routers(repo)

            agents = repo / "AGENTS.md"
            agents.write_text("| File | Role |\n|---|---|\n| `src/a.py` | First |\n", encoding="utf-8")
            with_agents = benchmark._hash_routers(repo)
            self.assertNotEqual(with_agents, base)

            agents.write_text("| File | Role |\n|---|---|\n| `src/a.py` | Second |\n", encoding="utf-8")
            changed_agents = benchmark._hash_routers(repo)
            self.assertNotEqual(changed_agents, with_agents)

            git_agents = repo / ".git" / "AGENTS.md"
            git_agents.parent.mkdir(parents=True, exist_ok=True)
            git_agents.write_text("ignored\n", encoding="utf-8")
            self.assertEqual(benchmark._hash_routers(repo), changed_agents)

            external_dir = Path(outer) / "outside"
            external_dir.mkdir()
            external_agents = external_dir / "AGENTS.md"
            external_agents.write_text("secret-outside\n", encoding="utf-8")
            sub = repo / "sub"
            sub.mkdir()
            symlink = sub / "AGENTS.md"
            symlink.symlink_to(external_agents)

            real_read_bytes = Path.read_bytes

            def guarded_read_bytes(path_obj):
                self.assertNotEqual(path_obj, symlink, "out-of-repo AGENTS.md symlink must never be read")
                return real_read_bytes(path_obj)

            with patch.object(Path, "read_bytes", guarded_read_bytes):
                with_symlink = benchmark._hash_routers(repo)
            self.assertEqual(with_symlink, changed_agents)


if __name__ == "__main__":
    unittest.main()
