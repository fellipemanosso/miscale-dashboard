import urllib.error

import pytest

from app import zepp

from .test_api import client

TOKEN = "T" * 40


def test_expired_token_is_reported_as_rejected(monkeypatch):
    def refuse(*args, **kwargs):
        raise urllib.error.HTTPError("https://zepp", 401, "invalid token", {}, None)
    monkeypatch.setattr(zepp.urllib.request, "urlopen", refuse)
    with pytest.raises(zepp.Rejected):
        zepp.fetch(1)


def test_token_endpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(zepp, "USER", "42")
    monkeypatch.setattr(zepp, "token", "old")
    c, main = client(tmp_path)
    body = {"token": TOKEN, "user": "42"}
    with c:
        # Off until a secret is set.
        monkeypatch.setattr(zepp, "SECRET", "")
        assert c.post("/api/zepp/token", json=body).status_code == 404

        monkeypatch.setattr(zepp, "SECRET", "s3cret")
        assert c.post("/api/zepp/token", json=body, headers={"X-Zepp-Secret": "nope"}).status_code == 403
        assert c.post("/api/zepp/token", json={**body, "user": "7"}, headers={"X-Zepp-Secret": "s3cret"}).status_code == 409
        assert zepp.token == "old"

        r = c.post("/api/zepp/token", json=body, headers={"X-Zepp-Secret": "s3cret"})
        assert r.json() == {"ok": True, "changed": True}
        assert zepp.token == TOKEN
        assert main.ZEPP_TOKEN_FILE.read_text() == TOKEN
        # The same token again changes nothing.
        r = c.post("/api/zepp/token", json=body, headers={"X-Zepp-Secret": "s3cret"})
        assert r.json() == {"ok": True, "changed": False}

    # A restart picks the saved token up over the one in the environment.
    monkeypatch.setattr(zepp, "token", "from-env")
    zepp.load(main.ZEPP_TOKEN_FILE)
    assert zepp.token == TOKEN
