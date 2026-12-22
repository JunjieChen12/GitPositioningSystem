"""Tests for reading a repository's root router document."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from repo_router.parser import RouterParseError, parse_router
from repo_router.router import RouterError, load_router, read_root_router, router_path


class ReadRootRouterTests(unittest.TestCase):
    def test_reads_root_router_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ROUTER.md").write_text("# Router\n\nHello.\n", encoding="utf-8")

            self.assertEqual(read_root_router(root), "# Router\n\nHello.\n")

    def test_missing_repository_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing"

            with self.assertRaisesRegex(RouterError, "Repository directory does not exist"):
                read_root_router(missing)

    def test_missing_router_document(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RouterError, "ROUTER.md does not exist"):
                read_root_router(directory)

    def test_agents_table_is_loaded_and_router_path_returned(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "x.py").touch()
            (root / "AGENTS.md").write_text("| File | Role |\n|---|---|\n| x.py | source |\n", encoding="utf-8")
            self.assertEqual(load_router(root, root).files[0].path, "x.py")
            self.assertEqual(router_path(root, root), root / "AGENTS.md")
            malformed = "## Directories\n- broken entry without separator\n"
            (root / "ROUTER.md").write_text(malformed, encoding="utf-8")
            with self.assertRaises(RouterParseError):
                parse_router(malformed)
            self.assertEqual(router_path(root, root), root / "ROUTER.md")
            with self.assertRaises(RouterParseError):
                load_router(root, root)

    def test_prose_agents_is_absent_and_external_symlink_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root = Path(directory)
            (root / "AGENTS.md").write_text("No tables", encoding="utf-8")
            self.assertIsNone(load_router(root, root))
            (root / "AGENTS.md").unlink()
            (root / "secret.py").touch()
            outside_agents = Path(outside) / "AGENTS.md"
            outside_agents.write_text("| File | Role |\n|---|---|\n| secret.py | leaked |\n", encoding="utf-8")
            link = root / "AGENTS.md"
            link.symlink_to(outside_agents)

            read_paths = []
            real_read_text = Path.read_text

            def recording_read_text(path, *args, **kwargs):
                read_paths.append(path)
                return real_read_text(path, *args, **kwargs)

            with patch.object(Path, "read_text", autospec=True, side_effect=recording_read_text):
                self.assertIsNone(load_router(root, root))
                self.assertIsNone(router_path(root, root))

            forbidden = {link, link.resolve(), outside_agents, outside_agents.resolve()}
            self.assertFalse(any(path in forbidden or path.resolve() in forbidden for path in read_paths), read_paths)

    def test_router_is_a_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "ROUTER.md").mkdir()

            with self.assertRaisesRegex(RouterError, "ROUTER.md does not exist"):
                read_root_router(directory)
