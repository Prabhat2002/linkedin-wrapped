from __future__ import annotations

import pytest

from auth.linkedin_oauth import OAuthError, StateStore, build_authorization_url, handle_callback
from auth.token_manager import EphemeralToken
from config.settings import Settings


def _settings(**kw) -> Settings:
    base = dict(linkedin_client_id="cid", linkedin_client_secret="sec", linkedin_redirect_uri="https://app.example/",
                llm_api_key="", llm_base_url="x", llm_model="m", llm_timeout=5, max_upload_mb=10, max_zip_uncompressed_mb=50)
    base.update(kw)
    return Settings(**base)


class FakeResp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


class FakeHttp:
    def __init__(self, token_status=200):
        self.calls = []
        self.token_status = token_status

    def post(self, url, **kw):
        self.calls.append(("post", url))
        return FakeResp(self.token_status, {"access_token": "tok-secret"})

    def get(self, url, **kw):
        self.calls.append(("get", url, kw["headers"]["Authorization"]))
        return FakeResp(200, {"given_name": "Pat", "family_name": "Example", "picture": "https://media.licdn.com/p.jpg",
                              "email": "pat@example.com", "locale": {"country": "US", "language": "en"}})


def test_state_is_single_use():
    store = StateStore()
    s = store.create()
    assert store.consume(s) is True
    assert store.consume(s) is False  # replay rejected


def test_unknown_none_and_empty_state_rejected():
    store = StateStore()
    assert not store.consume("forged")
    assert not store.consume(None)
    assert not store.consume("")


def test_state_expires():
    store = StateStore(ttl_seconds=-1)
    assert store.consume(store.create()) is False


def test_state_store_is_bounded():
    store = StateStore(max_entries=5)
    for _ in range(50):
        store.create()
    assert len(store._items) <= 5


def test_authorization_url_has_minimal_scopes_and_state():
    url = build_authorization_url(_settings(), "STATE123")
    assert "state=STATE123" in url and "scope=openid+profile+email" in url
    assert "client_secret" not in url


def test_authorization_url_requires_configuration():
    with pytest.raises(OAuthError):
        build_authorization_url(_settings(linkedin_client_id=""), "s")


def test_callback_success_drops_email_and_token():
    store, http = StateStore(), FakeHttp()
    prof = handle_callback({"code": "abc", "state": store.create()}, _settings(), store=store, http=http)
    assert prof.full_name == "Pat Example"
    assert not hasattr(prof, "email") and "pat@example.com" not in repr(prof)
    assert prof.locale == "US-en"
    assert http.calls[1][2] == "Bearer tok-secret"  # used once for userinfo


def test_callback_rejects_bad_state_before_using_code():
    store, http = StateStore(), FakeHttp()
    with pytest.raises(OAuthError):
        handle_callback({"code": "abc", "state": "forged"}, _settings(), store=store, http=http)
    assert http.calls == []  # code was never exchanged


def test_callback_user_denied():
    with pytest.raises(OAuthError):
        handle_callback({"error": "user_cancelled_authorize"}, _settings(), store=StateStore(), http=FakeHttp())


def test_callback_token_exchange_failure_is_generic():
    store = StateStore()
    with pytest.raises(OAuthError) as e:
        handle_callback({"code": "abc", "state": store.create()}, _settings(), store=store, http=FakeHttp(token_status=400))
    assert "abc" not in str(e.value)


def test_ephemeral_token_never_leaks_and_clears():
    t = EphemeralToken("super-secret")
    assert "super-secret" not in repr(t) and "super-secret" not in str(t)
    with t:
        assert t.header()["Authorization"] == "Bearer super-secret"
    with pytest.raises(RuntimeError):
        t.header()
