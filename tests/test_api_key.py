import os

import pytest

from repo_router import jev


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    path = tmp_path / "openrouter-key"
    path.write_text("file-key\n")
    path.chmod(0o600)
    monkeypatch.setattr(jev, "KEY_FILE", str(path))
    return path


@pytest.mark.parametrize("value", [None, "", "  "])
def test_private_file_supplies_missing_key(key_file, monkeypatch, value):
    if value is not None:
        monkeypatch.setenv("OPENROUTER_API_KEY", value)
    assert jev.JevRoutingStrategy().api_key == "file-key"


def test_environment_wins(key_file, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "env-key")
    assert jev.openrouter_api_key() == "env-key"


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
@pytest.mark.parametrize("mode", [0o640, 0o604])
def test_file_others_can_read_is_ignored(key_file, mode):
    key_file.chmod(mode)
    assert jev.openrouter_api_key() is None


def test_missing_empty_or_undecodable_file(key_file):
    key_file.write_bytes(b"\xff")
    assert jev.openrouter_api_key() is None
    key_file.write_text("\n")
    assert jev.openrouter_api_key() is None
    key_file.unlink()
    assert jev.openrouter_api_key() is None
