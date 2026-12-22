"""Access router documents in a repository."""

from pathlib import Path

from repo_router.parser import RouterDocument, parse_agents_router, parse_router


class RouterError(Exception):
    """A repository router document could not be read."""


def read_root_router(repository: str | Path) -> str:
    """Return the contents of the usable root router."""
    root = Path(repository)
    if not root.is_dir():
        raise RouterError(f"Repository directory does not exist: {root}")

    router = router_path(root, root)
    if router is None:
        raise RouterError(f"ROUTER.md does not exist in repository directory: {root} (and there is no usable AGENTS.md)")

    try:
        return router.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        label = "ROUTER.md" if router.name == "ROUTER.md" else "AGENTS.md"
        raise RouterError(f"Cannot read {label} at {router}: {exc}") from exc


def _contained_agents(folder: Path, root: Path) -> Path | None:
    path = folder / "AGENTS.md"
    if not path.is_file():
        return None
    try:
        if path.resolve().is_relative_to(root.resolve()):
            return path
    except (OSError, RuntimeError):
        pass
    return None


def router_path(folder: Path, root: Path) -> Path | None:
    """Return the router file path without parsing ROUTER.md."""
    folder = Path(folder)
    if (folder / "ROUTER.md").is_file():
        return folder / "ROUTER.md"
    agents = _contained_agents(folder, root)
    if agents is None:
        return None
    try:
        return agents if (doc := parse_agents_router(agents.read_text(encoding="utf-8"), folder, root)).directories or doc.files else None
    except (OSError, UnicodeError):
        return None


def load_router(folder: Path, root: Path) -> RouterDocument | None:
    """Load ROUTER.md first, or a usable contained AGENTS.md table."""
    folder = Path(folder)
    router = folder / "ROUTER.md"
    if router.is_file():
        try:
            return parse_router(router.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            raise RouterError(f"Cannot read ROUTER.md at {router}: {exc}") from exc
    agents = _contained_agents(folder, root)
    if agents is None:
        return None
    try:
        document = parse_agents_router(agents.read_text(encoding="utf-8"), folder, root)
    except (OSError, UnicodeError):
        return None
    return document if document.directories or document.files else None
