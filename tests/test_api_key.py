from http.client import BadStatusLine
import json
import os
from unittest.mock import MagicMock

import pytest

from repo_router import jev
from repo_router.parser import FileEntry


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


@pytest.mark.parametrize("contents", ["secret-one\nsecret-two\n", "secret-\u00e9\n"])
def test_malformed_key_is_rejected_without_showing_it(key_file, contents):
    key_file.write_text(contents, encoding="utf-8")
    strategy = jev.JevRoutingStrategy()
    with pytest.raises(jev.JevConfigurationError) as error:
        strategy.decide("task", [FileEntry("main.py", "App")])
    assert "secret" not in str(error.value)


def test_unknown_route_id_redacts_key(key_file, monkeypatch):
    response = MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps(
        {"answers": {"route": {"choice": "x-file-key"}}}).encode()
    monkeypatch.setattr(jev, "urlopen", lambda *a, **k: response)
    with pytest.raises(jev.JevResponseError) as error:
        jev.JevRoutingStrategy().decide("task", [FileEntry("main.py", "App")])
    assert "file-key" not in str(error.value)


def test_malformed_http_response_hides_key(key_file, monkeypatch):
    monkeypatch.setattr(jev, "urlopen", MagicMock(side_effect=BadStatusLine("file-key")))
    with pytest.raises(jev.JevResponseError) as error:
        jev.JevRoutingStrategy().decide("task", [FileEntry("main.py", "App")])
    assert "file-key" not in str(error.value)
