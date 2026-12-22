"""Tests for parsing ROUTER.md into structured data."""

import unittest
import tempfile
from pathlib import Path

from repo_router.parser import (
    DirectoryEntry,
    FileEntry,
    RouterDocument,
    RouterParseError,
    parse_router,
    parse_agents_router,
)


class ParseRouterTests(unittest.TestCase):
    def test_valid_router(self):
        contents = """# Router

## Purpose
Backend application logic.

## Directories
- auth/ — authentication and authorization
- users/ — user account management

## Important Files
- app.py — application entry point
"""

        self.assertEqual(
            parse_router(contents),
            RouterDocument(
                purpose="Backend application logic.",
                directories=[
                    DirectoryEntry("auth/", "authentication and authorization"),
                    DirectoryEntry("users/", "user account management"),
                ],
                files=[FileEntry("app.py", "application entry point")],
            ),
        )

    def test_missing_sections_are_empty(self):
        self.assertEqual(parse_router("# Router\n"), RouterDocument())
        self.assertEqual(
            parse_router("## Purpose\nOnly a purpose.\n"),
            RouterDocument(purpose="Only a purpose."),
        )

    def test_empty_entry_sections(self):
        self.assertEqual(
            parse_router("## Directories\n\n## Important Files\n\n"),
            RouterDocument(),
        )

    def test_unrelated_section_is_ignored(self):
        self.assertEqual(
            parse_router("## Directories\n- src/ — source\n## Notes\nnot an entry\n"),
            RouterDocument(directories=[DirectoryEntry("src/", "source")]),
        )

    def test_malformed_list_entries(self):
        for section, entry in (
            ("Directories", "- auth/"),
            ("Directories", "- — missing path"),
            ("Important Files", "- app.py —"),
            ("Important Files", "app.py — missing bullet"),
        ):
            with self.subTest(section=section, entry=entry):
                with self.assertRaisesRegex(RouterParseError, "line 2"):
                    parse_router(f"## {section}\n{entry}\n")

    def test_agents_tables_read_paths_and_merge_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "docs/guide.md").touch()
            (root / "one.py").touch()
            (root / "two.py").touch()
            (root / "folder").mkdir()
            text = ("| File | Role | Extra |\n|---|---|---|\n"
                    "| `one.py` and `two.py` | code | — |\n"
                    "| [guide](docs/guide.md#intro) | guide | detail |\n"
                    "| folder/ | slash |\n| folder | existing |\n"
                    "| one.py | again |\n| absent.py | ignored |\n"
                    "| AGENTS.md | self |\n| docs/plans/<slug>/ | placeholder |\n")
            (root / "AGENTS.md").touch()
            doc = parse_agents_router(text, root, root)
            self.assertEqual(doc.files, [FileEntry("one.py", "code — again"), FileEntry("two.py", "code"),
                                          FileEntry("docs/guide.md", "guide — detail")])
            self.assertEqual(doc.directories, [DirectoryEntry("folder/", "slash — existing")])

    def test_agents_ignores_bad_tables_and_splits_escaped_pipe(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.py").touch()
            text = "prose\n| Kind | Path |\n| file | a.py |\n\n| File | Role |\n|---|---|\n| `a.py` | left \\| right |\n"
            doc = parse_agents_router(text, root, root)
            self.assertEqual(doc.files, [FileEntry("a.py", "left \\| right")])
            self.assertEqual(parse_agents_router("just prose", root, root), RouterDocument())


if __name__ == "__main__":
    unittest.main()
