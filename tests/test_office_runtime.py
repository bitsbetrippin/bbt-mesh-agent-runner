import json
import urllib.request
from io import BytesIO

import pytest

from localagents import mesh


URL = "http://127.0.0.1:33819"


def test_default_runner_preserves_unauthenticated_local_compatibility(monkeypatch):
    monkeypatch.delenv("BBT_OFFICE_RUNTIME_KEY", raising=False)
    assert mesh.runtime_headers(URL) == {"Content-Type": "application/json"}


def test_office_header_bound_to_a_single_loopback_port(monkeypatch):
    key = "e" * 64
    monkeypatch.setenv("BBT_OFFICE_RUNTIME_URL", URL)
    monkeypatch.setenv("BBT_OFFICE_RUNTIME_KEY", key)
    seen = []

    def capture(self, req, **kwargs):
        seen.append((req.full_url, req.get_header("Authorization")))
        return BytesIO(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", capture)
    assert mesh.request(URL, "/props")["ok"] is True
    assert seen == [(URL + "/props", "Bearer " + key)]
    for other in (URL + "0", URL + "/path", "http://127.0.0.1:33820",
                  "http://example.org:33819", "http://localhost:33819", URL + "@example.org"):
        with pytest.raises(ValueError):
            mesh.runtime_headers(other)
    for key in ("", "a" * 63, "x" * 64, "b" * 64 + "\n"):
        monkeypatch.setenv("BBT_OFFICE_RUNTIME_KEY", key)
        with pytest.raises(ValueError):
            mesh.runtime_headers(URL)
