"""Official LinkedIn API connector (OpenID Connect only).

With the self-serve "Sign In with LinkedIn using OpenID Connect" product, the
only data available is name / picture / locale. This module maps that to a
Dataset and fetches the profile picture so it can be placed on the PDF/PNG.
"""
from __future__ import annotations

import requests

from auth.linkedin_oauth import OAuthProfile
from connectors.data_normalizer import Dataset, finalize_dataset

MAX_PHOTO_BYTES = 5 * 1024 * 1024
ALLOWED_PHOTO_HOSTS = ("licdn.com",)


def profile_to_dataset(profile: OAuthProfile) -> Dataset:
    ds = Dataset(sources=["LinkedIn sign-in (OpenID Connect)"])
    ds.profile = {
        "first_name": profile.first_name,
        "last_name": profile.last_name,
        "picture_url": profile.picture_url,
        "locale": profile.locale,
    }
    return finalize_dataset(ds)


def fetch_photo(url: str, http=requests) -> bytes | None:
    """Fetch the OIDC profile photo (HTTPS + LinkedIn CDN only; size-capped)."""
    from urllib.parse import urlparse

    parsed = urlparse(url or "")
    host = parsed.hostname or ""
    if parsed.scheme != "https" or not any(host == h or host.endswith("." + h) for h in ALLOWED_PHOTO_HOSTS):
        return None
    try:
        resp = http.get(url, timeout=10, stream=False)
        if resp.status_code != 200 or len(resp.content) > MAX_PHOTO_BYTES:
            return None
        if not resp.headers.get("Content-Type", "").startswith("image/"):
            return None
        return resp.content
    except requests.RequestException:
        return None
