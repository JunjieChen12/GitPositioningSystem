"""Tests for the offline benchmark runner."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from repo_router import benchmark


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "src").mkdir()
        (self.root / "src" / "thing.py").write_text("x")
        (self.root / "ROUTER.md").write_text("## Important Files\n- src/thing.py — thing\n")
        self.tasks = self.root / "tasks.json"
        self.tasks.write_text(json.dumps({"repository": "demo", "tasks": [
            {"id": "one", "task": "find thing", "expected": ["src/thing.py"]},
            {"id": "two", "task": "find the module", "expected": ["src/thing.py"]}]}))

    def test_task_validation_names_task_and_problem(self):
        raw = json.loads(self.tasks.read_text()); raw["tasks"][1]["expected"] = ["absent"]
        self.tasks.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError, "two: expected path is not a file"):
            benchmark._load_tasks(self.tasks, self.root)

    def test_scoring_and_root_exclusion_and_precision(self):
        self.assertEqual(benchmark._score(["src/thing.py"], ["."], ["src/thing.py"]), (True, True))
        self.assertEqual(benchmark._score([], ["."], ["src/thing.py"]), (False, False))
        r = benchmark._record
        with patch.object(benchmark, "route_repository_multi", return_value=type("R", (), {"paths": ["src/thing.py", "src/no.py"], "search_roots": ["."], "status": type("S", (), {"value": "found"})()})()):
            with patch.object(benchmark, "JevRoutingStrategy", return_value=object()):
                rec = r(self.root, {"id": "x", "task": "x", "expected": ["src/thing.py"]}, "jev-multi")
        self.assertEqual(rec["precision"], 0.5)

    def test_usage_once_per_hosted_call_partial_and_empty(self):
        calls = [{"hosted": True, "usage": {"prompt_tokens": 4, "completion_tokens": 2, "cost": .1}},
                 {"hosted": True, "usage": {"input_tokens": 3, "output_tokens": 1, "cost": .2}}]
        self.assertEqual(benchmark._usage(calls), (2, 7, 3, 10, .30000000000000004))
        self.assertEqual(benchmark._usage([{"hosted": False, "usage": None}]), (0, 0, 0, 0, 0))
        self.assertEqual(benchmark._usage(calls + [{"hosted": True, "usage": {"input_tokens": 1}}]), (3, 8, None, None, None))
        class EmptyStrategy:
            def decide_many(self, task, entries, **kwargs): return []
            def decision_metadata(self): return {"usage": {"input_tokens": 99}}
        wrapped = benchmark.RecordingStrategy(EmptyStrategy(), True)
        wrapped.decide_many("task", [])
        self.assertEqual(benchmark._usage(wrapped.invocations), (0, 0, 0, 0, 0))

    def test_raise_is_timed_and_prior_invocations_preserved(self):
        class Fake:
            n = 0
            def decide(self, task, entries):
                self.n += 1
                if self.n == 2: raise RuntimeError("boom")
                return None
            def decision_metadata(self): return {"usage": {"input_tokens": 1}}
        s = benchmark.RecordingStrategy(Fake(), True)
        s.decide("a", [1])
        with self.assertRaises(RuntimeError): s.decide("b", [1])
        self.assertEqual(len(s.invocations), 2)
        self.assertGreaterEqual(s.invocations[1]["seconds"], 0)
        self.assertIsNone(s.invocations[1]["usage"])

    def test_task_error_recorded_and_continue(self):
        original = benchmark.route_repository
        def fake(repo, task, strategy):
            if task == "find thing": raise ValueError("bad")
            return original(repo, task, strategy)
        with patch.object(benchmark, "route_repository", side_effect=fake):
            records = [benchmark._record(self.root, item, "keyword") for item in benchmark._load_tasks(self.tasks, self.root)["tasks"]]
        self.assertIn("ValueError: bad", records[0]["error"])
        self.assertIsNone(records[1]["error"])

    def test_compare_warnings_results_output_and_key_skip(self):
        compare = self.root / "old.json"
        compare.write_text(json.dumps({"version": 1, "repository": "old", "tasks_sha256": "x", "routers_sha256": "y", "jev_model": "old", "modes": {}}))
        out = self.root / "out.json"
        stdout = io.StringIO()
        with patch.object(benchmark, "openrouter_api_key", return_value=None), contextlib.redirect_stdout(stdout):
            code = benchmark.main([str(self.root), str(self.tasks), "--out", str(out), "--compare", str(compare)])
        self.assertEqual(code, 0)
        self.assertIn("jev modes skipped", stdout.getvalue().lower())
        self.assertIn("warning: tasks_sha256 differs", stdout.getvalue())
        self.assertEqual(json.loads(out.read_text())["version"], 1)
        bad = self.root / "bad.json"; bad.write_text('{"version":2}')
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(benchmark.main([str(self.root), str(self.tasks), "--compare", str(bad)]), 1)

    def test_validation_matrix_prevents_routes(self):
        invalids = [([], "tasks"), ([{"id":"x","task":"","expected":["src/thing.py"]}], "task"), ([{"id":"x","task":"ok","expected":[]}], "expected"), ([{"id":"x","task":"ok","expected":["absent"]}], "not a file"), ([{"id":"x","task":"ok","expected":["../x"]}], "normalized"), ([{"id":"x","task":"ok","expected":[str((self.root / "src/thing.py").resolve())]}], "normalized")]
        for tasks, problem in invalids:
            self.tasks.write_text(json.dumps({"tasks": tasks}))
            err = io.StringIO()
            with patch.object(benchmark, "route_repository", side_effect=AssertionError("route ran")), contextlib.redirect_stderr(err):
                self.assertEqual(benchmark.main([str(self.root), str(self.tasks), "--modes", "keyword"]), 1)
            self.assertIn(problem, err.getvalue())
        duplicate = [{"id":"x","task":"a","expected":["src/thing.py"]},{"id":"x","task":"b","expected":["src/thing.py"]}]
        self.tasks.write_text(json.dumps({"tasks":duplicate}))
        err=io.StringIO()
        with contextlib.redirect_stderr(err): self.assertEqual(benchmark.main([str(self.root),str(self.tasks),"--modes","keyword"]),1)
        self.assertIn("x",err.getvalue()); self.assertIn("duplicate",err.getvalue())

    def test_area_precision_and_root_search_exclusion(self):
        self.assertEqual(benchmark._score(["src"], [], ["src/thing.py"]), (False, True))
        self.assertEqual(benchmark._score(["."], [""], ["src/thing.py"]), (False, False))
        with patch.object(benchmark,"route_repository_multi",return_value=type("R",(),{"paths":[],"search_roots":["src/thing.py"],"status":type("S",(),{"value":"found"})()})()), patch.object(benchmark,"JevRoutingStrategy",return_value=object()):
            rec=benchmark._record(self.root,{"id":"x","task":"x","expected":["src/thing.py"]},"jev-multi")
        self.assertIsNone(rec["precision"]); self.assertFalse(rec["area_hit"])

    def test_empty_decide_is_not_hosted_and_raising_timing(self):
        class Fake:
            def decide(self, task, entries):
                if entries: time.sleep(.01); raise RuntimeError("broken")
                return None
            def decision_metadata(self): return {"usage":{"input_tokens":9}}
        import time
        rec=benchmark.RecordingStrategy(Fake(),True)
        rec.decide("x",[])
        with self.assertRaises(RuntimeError): rec.decide("x",[1])
        self.assertGreaterEqual(rec.invocations[1]["seconds"],.01)
        self.assertEqual(benchmark._usage(rec.invocations)[0],1)

    def test_modes_and_compare_json_shape(self):
        err=io.StringIO()
        with patch.object(benchmark,"openrouter_api_key",return_value=None), contextlib.redirect_stderr(err):
            self.assertEqual(benchmark.main([str(self.root),str(self.tasks),"--modes","jev"]),1)
        with self.assertRaises(SystemExit): benchmark.main([str(self.root),str(self.tasks),"--modes","bad"])
        for contents in ("[]", "{bad"):
            bad=self.root/"bad.json"; bad.write_text(contents); err=io.StringIO()
            with contextlib.redirect_stderr(err): self.assertEqual(benchmark.main([str(self.root),str(self.tasks),"--modes","keyword","--compare",str(bad)]),1)
            self.assertIn("comparison file",err.getvalue())

    def test_shipped_gitgps_tasks_validate(self):
        repo = Path(__file__).resolve().parents[1]
        benchmark._load_tasks(repo / "benchmarks/tasks/gitgps.json", repo)


if __name__ == "__main__":
    unittest.main()
