"""LinkedIn "Sign In with LinkedIn using OpenID Connect" (OAuth 2.0 authorization code flow).

Honest scope statement: with the self-serve OIDC product the app can read only
name, profile picture and (optionally) email. Messages, posts, analytics,
connections and referrals are NOT available through LinkedIn's public API.

Streamlit loses ``st.session_state`` when the browser returns from LinkedIn
(full page navigation => new session), so OAuth ``state`` values live in a
process-level, single-use, short-lived store instead.
"""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlencode

import requests

from auth.token_manager import EphemeralToken
from config.settings import OAUTH_SCOPES, Settings
from utils.privacy import get_logger

log = get_logger()

AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
HTTP_TIMEOUT = 15

API_LIMITATIONS = (
    "LinkedIn's official sign-in only shares your **name, profile photo and (optionally) email**. "
    "Messages, posts, post analytics, connections and referrals are **not** available through the "
    "public API. To analyse them, upload your own LinkedIn data export "
    "(Settings & Privacy -> Data privacy -> Get a copy of your data)."
)


class OAuthError(Exception):
    """User-presentable OAuth failure. Never contains tokens or codes."""


class StateStore:
    """Single-use, TTL-bounded CSRF state values (stored hashed)."""

    def __init__(self, ttl_seconds: int = 600, max_entries: int = 2000):
        self._ttl = ttl_seconds
        self._max = max_entries
        self._items: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(state: str) -> str:
        return hashlib.sha256(state.encode()).hexdigest()

    def _purge(self, now: float) -> None:
        for k in [k for k, exp in self._items.items() if exp <= now]:
            del self._items[k]
        while len(self._items) >= self._max:  # drop oldest
            self._items.pop(next(iter(self._items)))

    def create(self) -> str:
        state = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            self._purge(now)
            self._items[self._key(state)] = now + self._ttl
        return state

    def consume(self, state: str | None) -> bool:
        """True exactly once for a valid, unexpired state."""
        if not state or not isinstance(state, str):
            return False
        now = time.time()
        with self._lock:
            self._purge(now)
            return self._items.pop(self._key(state), None) is not None


STATE_STORE = StateStore()


@dataclass(frozen=True)
class OAuthProfile:
    first_name: str
    last_name: str
    picture_url: str
    locale: str = ""

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


def build_authorization_url(settings: Settings, state: str) -> str:
    if not settings.oauth_configured:
        raise OAuthError("LinkedIn sign-in is not configured on this deployment.")
    params = {
        "response_type": "code",
        "client_id": settings.linkedin_client_id,
        "redirect_uri": settings.linkedin_redirect_uri,
        "state": state,
        "scope": " ".join(OAUTH_SCOPES),
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def exchange_code(settings: Settings, code: str, http=requests) -> EphemeralToken:
    try:
        resp = http.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.linkedin_redirect_uri,
                "client_id": settings.linkedin_client_id,
                "client_secret": settings.linkedin_client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException as exc:
        log.warning("Token exchange network error: %s", type(exc).__name__)
        raise OAuthError("Could not reach LinkedIn. Please try again.") from exc
    if resp.status_code != 200:
        log.warning("Token exchange failed with HTTP %s", resp.status_code)
        raise OAuthError("LinkedIn rejected the sign-in request. Please try again.")
    token = (resp.json() or {}).get("access_token")
    if not token:
        raise OAuthError("LinkedIn did not return an access token.")
    return EphemeralToken(token)


def fetch_userinfo(token: EphemeralToken, http=requests) -> OAuthProfile:
    try:
        resp = http.get(USERINFO_URL, headers=token.header(), timeout=HTTP_TIMEOUT)
    except requests.RequestException as exc:
        log.warning("Userinfo network error: %s", type(exc).__name__)
        raise OAuthError("Could not read your LinkedIn profile.") from exc
    if resp.status_code != 200:
        log.warning("Userinfo failed with HTTP %s", resp.status_code)
        raise OAuthError("LinkedIn did not allow reading your basic profile.")
    data = resp.json() or {}
    locale = data.get("locale")
    if isinstance(locale, Mapping):  # LinkedIn returns {"country": "US", "language": "en"}
        locale = "-".join(str(v) for v in locale.values())
    # NOTE: the email address is deliberately discarded - it is not needed.
    return OAuthProfile(
        first_name=str(data.get("given_name", "")).strip(),
        last_name=str(data.get("family_name", "")).strip(),
        picture_url=str(data.get("picture", "")).strip(),
        locale=str(locale or ""),
    )


def handle_callback(
    params: Mapping[str, str],
    settings: Settings,
    *,
    store: StateStore = STATE_STORE,
    http=requests,
) -> OAuthProfile:
    """Validate the redirect and return the user's basic profile.

    Order matters: state is validated (and consumed) BEFORE the code is used.
    """
    if params.get("error"):
        # e.g. user_cancelled_login / user_cancelled_authorize
        raise OAuthError("Sign-in was cancelled or denied.")
    if not store.consume(params.get("state")):
        raise OAuthError("Invalid or expired sign-in request (state check failed). Please start again.")
    code = params.get("code")
    if not code:
        raise OAuthError("LinkedIn did not return an authorization code.")
    with exchange_code(settings, code, http=http) as token:
        return fetch_userinfo(token, http=http)
