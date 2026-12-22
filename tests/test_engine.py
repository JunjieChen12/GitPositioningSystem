"""Tests for recursive routing through repository documents."""

import json
import os
import tempfile
import shutil
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from repo_router.decision import KeywordRoutingStrategy
from repo_router.engine import RouteResult, RouteStatus, RouteTraceStep, route_repository, route_repository_multi
from repo_router.jev import JevRoutingStrategy
from repo_router.laya import LayaRoutingStrategy
from repo_router.router import RouterError
from repo_router.parser import DirectoryEntry, FileEntry


class MultiPathSequenceStrategy:
    def __init__(self, *paths): self.paths = paths
    def decide_many(self, task, entries, *, top_k=None, threshold=None):
        return [next(e for e in entries if e.path == p) for p in self.paths if any(e.path == p for e in entries)]


class PathSequenceStrategy:
    """Choose specified paths to verify that the engine delegates decisions."""

    def __init__(self, *paths):
        self.paths = iter(paths)
        self.calls = []

    def decide(self, task, entries):
        entries = list(entries)
        self.calls.append((task, [entry.path for entry in entries]))
        path = next(self.paths)
        return next((entry for entry in entries if entry.path == path), None)


class RouteRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        (self.root / "backend" / "auth").mkdir(parents=True)
        (self.root / "frontend").mkdir()
        (self.root / "ROUTER.md").write_text(
            "## Directories\n"
            "- backend/ — backend API and business logic\n"
            "- frontend/ — frontend application\n",
            encoding="utf-8",
        )
        (self.root / "backend" / "ROUTER.md").write_text(
            "## Directories\n- auth/ — authentication and authorization\n",
            encoding="utf-8",
        )
        (self.root / "backend" / "auth" / "ROUTER.md").write_text(
            "## Important Files\n"
            "- jwt.py — JWT creation and validation\n"
            "- login.py — login endpoints\n",
            encoding="utf-8",
        )
        (self.root / "frontend" / "ROUTER.md").write_text(
            "## Purpose\nFrontend application.\n", encoding="utf-8"
        )
        (self.root / "backend" / "auth" / "jwt.py").touch()
        (self.root / "backend" / "auth" / "login.py").touch()

    def test_routes_through_agents_table_routers(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "ROUTER.md").unlink()
        for folder in ("machine", "viewer/app", "protocol/app"):
            (self.root / folder).mkdir(parents=True)
        (self.root / "machine/service.js").touch()
        (self.root / "viewer/app/x.js").touch()
        (self.root / "protocol/app/lead.md").touch()
        (self.root / "AGENTS.md").write_text(
            "## Where to go\n\n"
            "| Area | Router | Purpose |\n"
            "| --- | --- | --- |\n"
            "| `machine/` | [AGENTS.md](machine/AGENTS.md) | machine service |\n"
            "| `viewer/` | [AGENTS.md](viewer/AGENTS.md) | viewer app |\n"
            "| `protocol/` | [AGENTS.md](protocol/AGENTS.md) | protocol rules |\n"
            "| — | — | empty row |\n"
            "| `docs/plans/<slug>/` | — | plan folder |\n\n"
            "## Layout\n\n"
            "| Kind | Path | Notes |\n"
            "| --- | --- | --- |\n"
            "| Code | `machine/` | duplicate layout |\n"
            "| Docs | `protocol/` | duplicate layout |\n",
            encoding="utf-8",
        )
        (self.root / "machine/AGENTS.md").write_text("| File | Role |\n|---|---|\n| `service.js` | service |\n", encoding="utf-8")
        (self.root / "viewer/AGENTS.md").write_text("| File | Role |\n|---|---|\n| `app/x.js` | viewer app |\n", encoding="utf-8")
        (self.root / "protocol/AGENTS.md").write_text("| File | Role |\n|---|---|\n| `app/` | app |\n", encoding="utf-8")
        (self.root / "protocol/app/AGENTS.md").write_text("| File | Role | Detail |\n|---|---|---|\n| `lead.md` | lead | protocol |\n", encoding="utf-8")
        self.assertEqual(list(self.root.rglob("ROUTER.md")), [])
        for steps, expected in (
            (("machine/", "service.js"), "machine/service.js"),
            (("viewer/", "app/x.js"), "viewer/app/x.js"),
            (("protocol/", "app/", "lead.md"), "protocol/app/lead.md"),
        ):
            strategy = PathSequenceStrategy(*steps)
            result = route_repository(self.root, "task", strategy)
            self.assertEqual(result.status, RouteStatus.FOUND)
            self.assertEqual(result.path, expected)
            for _, offered in strategy.calls:
                self.assertNotIn("AGENTS.md", offered)
        multi = route_repository_multi(
            self.root, "task", MultiPathSequenceStrategy("machine/", "viewer/", "protocol/",
                                                         "service.js", "app/x.js", "app/", "lead.md"),
            top_k=None,
        )
        self.assertIn("machine/service.js", multi.paths)
        self.assertIn("viewer/app/x.js", multi.paths)
        self.assertIn("protocol/app/lead.md", multi.paths)

    def test_agents_router_is_not_unlisted_and_acts_as_boundary(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "ROUTER.md").unlink()
        (self.root / "lib").mkdir()
        (self.root / "lib/a.py").touch()
        (self.root / "lib/b.py").touch()
        (self.root / "extra.py").touch()
        (self.root / "AGENTS.md").write_text(
            "| File | Role |\n|---|---|\n| `lib/a.py` | listed inside child |\n",
            encoding="utf-8",
        )
        (self.root / "lib/AGENTS.md").write_text(
            "| File | Role |\n|---|---|\n| `a.py` | child router entry |\n",
            encoding="utf-8",
        )
        strategy = PathSequenceStrategy("extra.py")
        result = route_repository(self.root, "task", strategy)
        self.assertEqual((result.status, result.path), (RouteStatus.FOUND, "extra.py"))
        offered = strategy.calls[0][1]
        self.assertNotIn("AGENTS.md", offered)
        self.assertNotIn("lib/b.py", offered)
        self.assertEqual(offered, ["lib/a.py", "lib/", "extra.py"])

    def test_router_md_repo_treats_prose_agents_as_ordinary_file(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "pkg").mkdir()
        (self.root / "pkg/AGENTS.md").write_text("Rules only, no path tables.\n", encoding="utf-8")
        (self.root / "ROUTER.md").write_text("## Directories\n- pkg/ — package\n", encoding="utf-8")
        strategy = PathSequenceStrategy("pkg/", "AGENTS.md")
        result = route_repository(self.root, "task", strategy)
        self.assertEqual((result.status, result.path), (RouteStatus.FOUND, "pkg/AGENTS.md"))
        self.assertEqual(strategy.calls[1][1], ["AGENTS.md"])

    def test_routes_through_nested_documents_to_file(self):
        task = "Where is JWT validation handled?"
        strategy = PathSequenceStrategy("backend/", "auth/", "jwt.py")

        result = route_repository(self.root, task, strategy)

        self.assertEqual(
            result,
            RouteResult(RouteStatus.FOUND, "backend/auth/jwt.py", "backend/auth"),
        )
        self.assertEqual(
            strategy.calls,
            [
                (task, ["backend/", "frontend/"]),
                (task, ["auth/"]),
                (task, ["jwt.py", "login.py"]),
            ],
        )

    def test_routes_with_keyword_strategy_when_each_level_has_matching_words(self):
        result = route_repository(
            self.root, "backend auth JWT validation", KeywordRoutingStrategy()
        )

        self.assertEqual(result.path, "backend/auth/jwt.py")
        self.assertEqual(result.status, RouteStatus.FOUND)
        self.assertEqual(
            result.trace,
            (
                RouteTraceStep(".", "backend/"),
                RouteTraceStep("backend", "auth/"),
                RouteTraceStep("backend/auth", "jwt.py"),
            ),
        )

    def test_laya_trace_preserves_confidence_and_probabilities(self):
        (self.root / "ROUTER.md").write_text(
            "## Important Files\n- target.py — selected file\n", encoding="utf-8"
        )
        (self.root / "target.py").touch()
        response = MagicMock()
        response.read.return_value = json.dumps(
            {
                "answers": {
                    "route": {
                        "choice": "target_py",
                        "confidence": 0.82,
                        "answer_confidence": 0.94,
                        "probabilities": {"target_py": 0.94},
                    }
                }
            }
        ).encode()
        response.__enter__.return_value = response

        with patch("repo_router.laya.urlopen", return_value=response):
            result = route_repository(self.root, "selected file", LayaRoutingStrategy())

        self.assertEqual(result.status, RouteStatus.FOUND)
        self.assertEqual(
            result.trace,
            (
                RouteTraceStep(
                    ".",
                    "target.py",
                    {
                        "confidence": 0.82,
                        "answer_confidence": 0.94,
                        "probabilities": {"target_py": 0.94},
                    },
                ),
            ),
        )

    def test_laya_routes_through_semantic_ids_to_nested_file(self):
        package = self.root / "src" / "repo_router"
        package.mkdir(parents=True)
        (self.root / "ROUTER.md").write_text(
            "## Directories\n- src/ — production source code\n",
            encoding="utf-8",
        )
        (self.root / "src" / "ROUTER.md").write_text(
            "## Directories\n- repo_router/ — routing package\n",
            encoding="utf-8",
        )
        (package / "ROUTER.md").write_text(
            "## Important Files\n- laya.py — local Laya routing integration\n",
            encoding="utf-8",
        )
        (package / "laya.py").touch()
        response = MagicMock()
        response.read.side_effect = [
            json.dumps({"answers": {"route": {"choice": choice_id}}}).encode()
            for choice_id in ("src", "repo_router", "laya_py")
        ]
        response.__enter__.return_value = response

        with patch("repo_router.laya.urlopen", return_value=response) as urlopen:
            result = route_repository(self.root, "Find the Laya integration", LayaRoutingStrategy())

        self.assertEqual(result.status, RouteStatus.FOUND)
        self.assertEqual(result.path, "src/repo_router/laya.py")
        self.assertEqual(
            result.trace,
            (
                RouteTraceStep(".", "src/"),
                RouteTraceStep("src", "repo_router/"),
                RouteTraceStep("src/repo_router", "laya.py"),
            ),
        )
        self.assertEqual(urlopen.call_count, 3)

    def test_jev_routes_through_semantic_ids_to_nested_file(self):
        package = self.root / "src" / "repo_router"
        package.mkdir(parents=True)
        (self.root / "ROUTER.md").write_text(
            "## Directories\n- src/ — production source code\n", encoding="utf-8"
        )
        (self.root / "src" / "ROUTER.md").write_text(
            "## Directories\n- repo_router/ — routing package\n", encoding="utf-8"
        )
        (package / "ROUTER.md").write_text(
            "## Important Files\n- laya.py — local Laya integration\n", encoding="utf-8"
        )
        (package / "laya.py").touch()
        response = MagicMock()
        response.read.side_effect = [
            json.dumps({"answers": {"route": {"choice": choice_id}}}).encode()
            for choice_id in ("src", "repo_router", "laya_py")
        ]
        response.__enter__.return_value = response

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}, clear=True):
            with patch("repo_router.jev.urlopen", return_value=response) as urlopen:
                result = route_repository(self.root, "Find Laya", JevRoutingStrategy())

        self.assertEqual(result.status, RouteStatus.FOUND)
        self.assertEqual(result.path, "src/repo_router/laya.py")
        self.assertEqual(
            result.trace,
            (
                RouteTraceStep(".", "src/"),
                RouteTraceStep("src", "repo_router/"),
                RouteTraceStep("src/repo_router", "laya.py"),
            ),
        )
        self.assertEqual(urlopen.call_count, 3)

    def test_no_matching_route_at_root(self):
        result = route_repository(self.root, "unrelated topic", KeywordRoutingStrategy())

        self.assertEqual(result, RouteResult(RouteStatus.NO_MATCH, None, "."))
        self.assertEqual(result.trace, (RouteTraceStep(".", None),))

    def test_no_matching_route_after_descent(self):
        result = route_repository(self.root, "unknown", PathSequenceStrategy("backend/", "missing"))

        self.assertEqual(result, RouteResult(RouteStatus.NO_MATCH, None, "backend"))

    def test_missing_nested_router_preserves_search_directory(self):
        (self.root / "backend" / "ROUTER.md").unlink()

        result = route_repository(self.root, "backend task", PathSequenceStrategy("backend/"))

        self.assertEqual(result, RouteResult(RouteStatus.MISSING_ROUTER, None, "backend"))
        self.assertEqual(result.trace, (RouteTraceStep(".", "backend/"),))

    def test_missing_target_preserves_search_directory(self):
        (self.root / "backend" / "auth" / "jwt.py").unlink()

        result = route_repository(
            self.root, "backend auth JWT validation", KeywordRoutingStrategy()
        )

        self.assertEqual(result, RouteResult(RouteStatus.MISSING_TARGET, None, "backend/auth"))

    def test_invalid_repository(self):
        with self.assertRaisesRegex(RouterError, "Repository directory does not exist"):
            route_repository(self.root / "absent", "task", KeywordRoutingStrategy())

        (self.root / "ROUTER.md").unlink()
        with self.assertRaisesRegex(RouterError, "ROUTER.md does not exist"):
            route_repository(self.root, "task", KeywordRoutingStrategy())

    def test_maximum_depth_preserves_next_search_directory(self):
        result = route_repository(
            self.root, "task", PathSequenceStrategy("backend/", "auth/"), max_depth=1
        )

        self.assertEqual(result, RouteResult(RouteStatus.MAX_DEPTH, None, "backend/auth"))

    def test_revisited_directory_stops(self):
        (self.root / "backend" / "ROUTER.md").write_text(
            "## Directories\n- ../ — repository root\n", encoding="utf-8"
        )

        result = route_repository(self.root, "task", PathSequenceStrategy("backend/", "../"))

        self.assertEqual(result, RouteResult(RouteStatus.CYCLE, None, "backend"))

    def test_route_cannot_leave_repository(self):
        (self.root / "ROUTER.md").write_text(
            "## Important Files\n- ../outside.py — outside repository\n", encoding="utf-8"
        )

        with self.assertRaisesRegex(RouterError, "Route path leaves repository"):
            route_repository(self.root, "task", PathSequenceStrategy("../outside.py"))

    def test_negative_max_depth_is_invalid(self):
        with self.assertRaisesRegex(ValueError, "max_depth"):
            route_repository(self.root, "task", KeywordRoutingStrategy(), max_depth=-1)

    def test_missing_file_target(self):
        (self.root / "backend" / "auth" / "jwt.py").unlink()

        result = route_repository(
            self.root,
            "task",
            PathSequenceStrategy("backend/", "auth/", "jwt.py"),
        )

        self.assertEqual(
            result,
            RouteResult(
                RouteStatus.MISSING_TARGET,
                None,
                "backend/auth",
            ),
        )

    def test_unlisted_sibling_is_offered_after_listed_entries(self):
        (self.root / "ROUTER.md").write_text("## Important Files\n- listed.py — listed\n", encoding="utf-8")
        (self.root / "backend" / "ROUTER.md").unlink()
        (self.root / "frontend" / "ROUTER.md").unlink()
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "listed.py").touch()
        (self.root / "config.py").touch()
        strategy = PathSequenceStrategy("config.py")
        result = route_repository(self.root, "task", strategy)
        self.assertEqual(strategy.calls[0][1], ["listed.py", "config.py"])
        self.assertEqual(result.status, RouteStatus.FOUND)
        self.assertEqual(result.path, "config.py")

    def test_routerless_folder_with_usable_file_can_be_entered(self):
        (self.root / "ROUTER.md").write_text("## Directories\n- pkg/ — package\n", encoding="utf-8")
        (self.root / "pkg").mkdir()
        (self.root / "pkg" / "config.py").touch()
        result = route_repository(self.root, "task", PathSequenceStrategy("pkg/", "config.py"))
        self.assertEqual(result.status, RouteStatus.FOUND)
        self.assertEqual(result.path, "pkg/config.py")

    def test_unlisted_directory_path_has_trailing_slash(self):
        (self.root / "ROUTER.md").write_text("## Important Files\n- listed.py — listed\n", encoding="utf-8")
        (self.root / "backend" / "ROUTER.md").unlink()
        (self.root / "frontend" / "ROUTER.md").unlink()
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "listed.py").touch()
        (self.root / "extra").mkdir()
        strategy = PathSequenceStrategy("extra/")
        route_repository(self.root, "task", strategy)
        self.assertEqual(strategy.calls[0][1], ["listed.py", "extra/"])

    def test_unlisted_eligibility_filters(self):
        (self.root / "ROUTER.md").write_text("## Important Files\n- listed.py — listed\n", encoding="utf-8")
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "listed.py").touch()
        for name in ("config.py", ".hidden.py", "ROUTER.md", "image.png", "id_rsa", "x.egg-info"):
            path = self.root / name
            if name.endswith("egg-info"):
                path.mkdir()
            elif name != "ROUTER.md":
                path.touch()
        pycache = self.root / "__pycache__"
        pycache.mkdir()
        (pycache / "x.py").touch()
        (self.root / "link.py").symlink_to(self.root / "config.py")
        entries = PathSequenceStrategy("config.py")
        route_repository(self.root, "task", entries)
        self.assertEqual(entries.calls[0][1], ["listed.py", "config.py"])

    def test_routerless_folder_with_only_subfolder_stays_missing_router(self):
        (self.root / "ROUTER.md").write_text("## Directories\n- pkg/ — package\n", encoding="utf-8")
        (self.root / "pkg" / "nested").mkdir(parents=True)
        result = route_repository(self.root, "task", PathSequenceStrategy("pkg/"))
        self.assertEqual(result.status, RouteStatus.MISSING_ROUTER)
        self.assertEqual(result.search_root, "pkg")

    def test_missing_listed_folder_is_missing_target(self):
        (self.root / "ROUTER.md").write_text("## Directories\n- absent/ — missing\n", encoding="utf-8")
        result = route_repository(self.root, "task", PathSequenceStrategy("absent/"))
        self.assertEqual(result.status, RouteStatus.MISSING_TARGET)
        self.assertEqual(result.search_root, ".")

    def test_covered_folder_files_are_offered_at_current_level(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "ROUTER.md").write_text(
            "## Important Files\n- flask/app.py — app\n## Directories\n- flask/json/ — json\n",
            encoding="utf-8",
        )
        (self.root / "flask" / "json").mkdir(parents=True)
        (self.root / "flask" / "app.py").touch()
        (self.root / "flask" / "config.py").touch()
        (self.root / "flask" / "json" / "tag.py").touch()
        strategy = PathSequenceStrategy("flask/config.py")
        route_repository(self.root, "task", strategy)
        self.assertEqual(strategy.calls[0][1], ["flask/json/", "flask/app.py", "flask/config.py"])

    def test_cap_drops_all_unlisted_entries(self):
        (self.root / "ROUTER.md").write_text("## Important Files\n- listed.py — listed\n", encoding="utf-8")
        (self.root / "listed.py").touch()
        for index in range(61):
            (self.root / f"f{index}.py").touch()
        strategy = PathSequenceStrategy("listed.py")
        route_repository(self.root, "task", strategy)
        self.assertEqual(strategy.calls[0][1], ["listed.py"])

    def test_sixty_unlisted_entries_are_offered(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "ROUTER.md").write_text("## Important Files\n- listed.py — listed\n")
        (self.root / "listed.py").touch()
        for index in range(60):
            (self.root / f"f{index}.py").touch()
        strategy = PathSequenceStrategy("listed.py")
        route_repository(self.root, "task", strategy)
        self.assertEqual(len(strategy.calls[0][1]), 61)

    def test_routerless_61_files_is_missing_router(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "ROUTER.md").write_text("## Directories\n- pkg/ — package\n")
        (self.root / "pkg").mkdir()
        for index in range(61):
            (self.root / "pkg" / f"f{index}.py").touch()
        result = route_repository(self.root, "task", PathSequenceStrategy("pkg/"))
        self.assertEqual((result.status, result.search_root), (RouteStatus.MISSING_ROUTER, "pkg"))

    def test_router_boundary_and_entries_with_router(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "lib").mkdir()
        (self.root / "lib" / "ROUTER.md").write_text("## Important Files\n")
        (self.root / "lib" / "a.py").touch()
        (self.root / "lib" / "b.py").touch()
        (self.root / "ROUTER.md").write_text("## Important Files\n- lib/a.py — listed\n")
        strategy = PathSequenceStrategy("lib/a.py")
        route_repository(self.root, "task", strategy)
        self.assertEqual(strategy.calls[0][1], ["lib/a.py", "lib/"])

    def test_nested_router_boundary_stops_covered_walk(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "lib" / "sub").mkdir(parents=True)
        (self.root / "lib" / "ROUTER.md").write_text("## Important Files\n")
        (self.root / "lib" / "sub" / "x.py").touch()
        (self.root / "lib" / "sub" / "y.py").touch()
        (self.root / "ROUTER.md").write_text("## Important Files\n- lib/sub/x.py — listed\n")
        strategy = PathSequenceStrategy("lib/sub/x.py")
        route_repository(self.root, "task", strategy)
        self.assertNotIn("lib/sub/y.py", strategy.calls[0][1])

    def test_safe_path_checks_repository_relative_child(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "build").mkdir()
        (self.root / "build" / "x.py").touch()
        (self.root / "build" / "y.py").touch()
        (self.root / "ROUTER.md").write_text("## Important Files\n- build/x.py — listed\n")
        strategy = PathSequenceStrategy("build/x.py")
        route_repository(self.root, "task", strategy)
        self.assertNotIn("build/y.py", strategy.calls[0][1])

    def test_single_missing_target_precedes_depth_limit(self):
        (self.root / "ROUTER.md").write_text("## Directories\n- absent/ — missing\n")
        result = route_repository(self.root, "task", PathSequenceStrategy("absent/"), max_depth=0)
        self.assertEqual((result.status, result.search_root), (RouteStatus.MISSING_TARGET, "."))

    def test_single_routerless_mostly_rst_dead_end(self):
        (self.root / "ROUTER.md").write_text("## Directories\n- pkg/ — package\n")
        (self.root / "pkg").mkdir()
        (self.root / "pkg" / "conf.py").touch()
        for index in range(3):
            (self.root / "pkg" / f"page{index}.rst").touch()
        result = route_repository(self.root, "task", PathSequenceStrategy("pkg/"))
        self.assertEqual((result.status, result.search_root), (RouteStatus.MISSING_ROUTER, "pkg"))

    def test_complete_router_entries_are_passed_unchanged(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        (self.root / "ROUTER.md").write_text("## Important Files\n- a.py — first\n## Directories\n- sub/ — second\n")
        (self.root / "a.py").touch()
        (self.root / "sub").mkdir()
        class CaptureEntries:
            def decide(self, task, entries):
                self.entries = list(entries)
                return self.entries[-1]

        strategy = CaptureEntries()
        route_repository(self.root, "task", strategy)
        self.assertEqual(strategy.entries, [DirectoryEntry("sub/", "second"), FileEntry("a.py", "first")])

    def test_listed_parent_folder_then_unlisted_file_routes(self):
        (self.root / "ROUTER.md").write_text("## Directories\n- pkg/ — package\n")
        (self.root / "pkg").mkdir()
        (self.root / "pkg" / "config.py").touch()
        result = route_repository(self.root, "task", PathSequenceStrategy("pkg/", "config.py"))
        self.assertEqual((result.status, result.path), (RouteStatus.FOUND, "pkg/config.py"))

    def test_symlinked_covered_folder_does_not_expose_outside_files(self):
        shutil.rmtree(self.root / "backend")
        shutil.rmtree(self.root / "frontend")
        outside = Path(self.temporary_directory.name).parent / (Path(self.temporary_directory.name).name + "-outside")
        outside.mkdir()
        self.addCleanup(shutil.rmtree, outside)
        (outside / "config.py").touch()
        (self.root / "ext").symlink_to(outside, target_is_directory=True)
        (self.root / "ROUTER.md").write_text("## Important Files\n- ext/a.py — listed\n", encoding="utf-8")
        strategy = PathSequenceStrategy("ext/a.py")
        with self.assertRaisesRegex(RouterError, "leaves repository"):
            route_repository(self.root, "task", strategy)
        self.assertEqual(strategy.calls[0][1], ["ext/a.py"])


if __name__ == "__main__":
    unittest.main()
