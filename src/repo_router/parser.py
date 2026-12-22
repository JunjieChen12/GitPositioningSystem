"""Parse the supported sections of a ROUTER.md document."""

from dataclasses import dataclass, field
from pathlib import Path
import re


@dataclass(frozen=True)
class DirectoryEntry:
    path: str
    description: str


@dataclass(frozen=True)
class FileEntry:
    path: str
    description: str


@dataclass
class RouterDocument:
    purpose: str = ""
    directories: list[DirectoryEntry] = field(default_factory=list)
    files: list[FileEntry] = field(default_factory=list)


class RouterParseError(ValueError):
    """A supported ROUTER.md section contains an invalid entry."""


_HEADING = re.compile(r"^##\s+(.+?)\s*$")
_ENTRY = re.compile(r"^\s*-\s+(.+?)\s+—\s+(.+?)\s*$")


def parse_router(contents: str) -> RouterDocument:
    """Parse purpose, directory entries, and important file entries.

    Missing sections produce empty values. Other sections are ignored.
    Entries must use ``- path — description`` on a single line.
    """
    document = RouterDocument()
    purpose_lines: list[str] = []
    section: str | None = None

    for line_number, line in enumerate(contents.splitlines(), start=1):
        heading = _HEADING.match(line)
        if heading:
            section = heading.group(1)
            continue

        if section == "Purpose":
            purpose_lines.append(line)
        elif section in ("Directories", "Important Files") and line.strip():
            entry = _ENTRY.match(line)
            if entry is None:
                raise RouterParseError(f"Malformed entry in {section} at line {line_number}: {line}")
            path, description = entry.groups()
            if section == "Directories":
                document.directories.append(DirectoryEntry(path, description))
            else:
                document.files.append(FileEntry(path, description))

    document.purpose = "\n".join(purpose_lines).strip()
    return document


_AGENT_LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_AGENT_CODE = re.compile(r"`([^`]+)`")


def parse_agents_router(contents: str, folder: Path, root: Path) -> RouterDocument:
    """Read existing first-column paths from AGENTS.md tables."""
    document = RouterDocument()
    root = root.resolve()
    tables: list[list[str]] = []
    current: list[str] = []
    for line in contents.splitlines():
        if line.strip().startswith("|"):
            current.append(line.strip())
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)

    def cells(line: str) -> list[str]:
        parts = re.split(r"(?<!\\)\|", line.strip())
        if parts and parts[0] == "":
            parts = parts[1:]
        if parts and parts[-1] == "":
            parts = parts[:-1]
        return [part.strip() for part in parts]

    entries: dict[str, DirectoryEntry | FileEntry] = {}
    for table in tables:
        if len(table) < 2:
            continue
        separator = cells(table[1])
        if not separator or any(not re.fullmatch(r"[-: ]+", cell) for cell in separator):
            continue
        for row in table[2:]:
            row_cells = cells(row)
            if not row_cells:
                continue
            first = row_cells[0]
            desc = " — ".join(c for c in row_cells[1:] if c not in ("", "—", "-"))
            codes = _AGENT_CODE.findall(first)
            paths = codes if codes else [(_AGENT_LINK.search(first).group(1).split("#", 1)[0]
                                          if _AGENT_LINK.search(first) else first)]
            for path in paths:
                path = path.strip()
                if (not path or "\x00" in path or path.startswith("/")
                        or any(ch.isspace() or ch in "<>*?{}" for ch in path)):
                    continue
                try:
                    rel = Path(path.rstrip("/"))
                    normalized = rel.as_posix()
                    if (rel.is_absolute() or ".." in rel.parts
                            or normalized in ("", ".", "AGENTS.md", "ROUTER.md")):
                        continue
                    candidate = folder / path
                    resolved = candidate.resolve(strict=True)
                    if not resolved.is_relative_to(root):
                        continue
                    is_dir = resolved.is_dir()
                except (OSError, RuntimeError, ValueError):
                    continue
                if path.endswith("/") and not is_dir:
                    continue
                if is_dir:
                    entry = DirectoryEntry(normalized + "/", desc)
                else:
                    entry = FileEntry(normalized, desc)
                key = normalized
                if key in entries:
                    old = entries[key]
                    merged = " — ".join(part for part in (old.description, desc) if part)
                    entries[key] = type(old)(old.path, merged)
                else:
                    entries[key] = entry
    for entry in entries.values():
        (document.directories if isinstance(entry, DirectoryEntry) else document.files).append(entry)
    return document
