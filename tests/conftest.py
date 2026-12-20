"""Tests must explicitly mock hosted calls; accidental paid requests fail locally."""

from unittest.mock import Mock

import pytest


@pytest.fixture(autouse=True)
def block_unmocked_model_requests(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    # Tests that clear the whole environment would otherwise find the real home's key.
    monkeypatch.setattr("repo_router.jev.KEY_FILE", str(tmp_path / "home/openrouter-key"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("WHEELCHAIR_SESSION_TOKEN", raising=False)
    monkeypatch.setattr("socket.socket.connect", Mock(side_effect=AssertionError(
        "Network calls are disabled in tests")))
    for module in ("repo_router.jev", "repo_router.laya"):
        monkeypatch.setattr(f"{module}.urlopen", Mock(side_effect=AssertionError(
            "Network calls must be explicitly mocked in tests")))
