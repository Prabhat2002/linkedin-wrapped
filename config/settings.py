"""Central configuration. All secrets come from environment variables or
Streamlit secrets - never from source code."""
from __future__ import annotations

import os
from dataclasses import dataclass

APP_NAME = "LinkedIn Recap"
TAGLINE = "Your professional year, uncovered."
OAUTH_SCOPES = ("openid", "profile", "email")  # minimal OIDC scopes
EARLIEST_YEAR = 2003  # LinkedIn launched in 2003

# Palette used by UI, charts, PDF and infographic.
NAVY = "#0B1F3A"
NAVY_PANEL = "#12294A"
NAVY_LIGHT = "#1B3A66"
SAP_BLUE = "#0A6ED1"
SAP_BLUE_LIGHT = "#4DA3FF"
GOLD = "#F0AB00"
TEXT = "#E8EEF7"
MUTED = "#8FA3BF"
GREEN = "#3FB68B"
ROSE = "#E0607E"
PALETTE = [SAP_BLUE_LIGHT, GOLD, GREEN, ROSE, "#9B8CFF", "#5CD6D6", "#F29E4C"]


def _get(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value and value.strip():
        return value.strip()
    try:  # Streamlit secrets (Community Cloud) - optional
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:  # no secrets file / not running in streamlit
        pass
    return default


@dataclass(frozen=True)
class Settings:
    linkedin_client_id: str
    linkedin_client_secret: str
    linkedin_redirect_uri: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    llm_timeout: int
    max_upload_mb: int
    max_zip_uncompressed_mb: int
    local_mode: bool = False
    local_profile: str = ""

    @property
    def oauth_configured(self) -> bool:
        return bool(
            self.linkedin_client_id and self.linkedin_client_secret and self.linkedin_redirect_uri
        )

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key)


def get_settings() -> Settings:
    """Read settings at call time (cheap) so tests/env changes are honoured."""

    def _int(name: str, default: int) -> int:
        try:
            return int(_get(name, str(default)))
        except ValueError:
            return default

    return Settings(
        linkedin_client_id=_get("LINKEDIN_CLIENT_ID"),
        linkedin_client_secret=_get("LINKEDIN_CLIENT_SECRET"),
        linkedin_redirect_uri=_get("LINKEDIN_REDIRECT_URI"),
        # Groq by default; any OpenAI-compatible endpoint works.
        llm_api_key=_get("GROQ_API_KEY") or _get("LLM_API_KEY"),
        llm_base_url=_get("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
        llm_model=_get("LLM_MODEL", "openai/gpt-oss-120b"),
        llm_timeout=_int("LLM_TIMEOUT", 45),
        max_upload_mb=_int("MAX_UPLOAD_MB", 200),
        max_zip_uncompressed_mb=_int("MAX_ZIP_UNCOMPRESSED_MB", 600),
        # Local mode: the app may open Chrome on THIS computer to read your own inbox (never on a server).
        local_mode=_get("LINKEDIN_RECAP_LOCAL") == "1",
        local_profile=_get("LINKEDIN_RECAP_PROFILE"),
    )
