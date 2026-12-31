"""Privacy helpers: redaction, safe logging, session deletion, notices."""
from __future__ import annotations

import logging
import re
from collections.abc import MutableMapping

PRIVACY_NOTICE = """
**How your data is handled**

- **Session-scoped.** Uploaded files and analysis results live only in this browser session's
  server memory. Nothing is written to a database by this app.
- **No token or cookie persistence.** If you sign in with LinkedIn, the access token is used
  once to read your name and photo, then discarded. We never ask for your LinkedIn password.
- **No content logging.** Message text, tokens and API keys are never written to logs.
- **AI is optional.** Numbers are computed with plain code. Only if you tick the AI box, a
  *summary of aggregate facts* is sent to the configured LLM provider (Groq by default).
  Short, redacted message snippets are sent **only** if you additionally consent to that.
- **You are in control.** Use *Delete my data now* at any time. Closing the tab ends the session.
- **Hosting.** On Streamlit Community Cloud your session runs on shared infrastructure that
  the app author does not control; its operators may keep their own operational logs.
  Do not upload data you are not comfortable processing there - or run the app locally.
- Unofficial tool, not affiliated with or endorsed by LinkedIn. Only analyse **your own** data.
"""

AI_SNIPPET_CONSENT = (
    "I also allow up to 10 short message snippets (emails, phone numbers and links removed; my name and the "
    "contact's name replaced by [name]) to be sent to the AI provider. Other people's names mentioned inside "
    "a message cannot be reliably removed."
)
AI_FACTS_CONSENT = (
    "I allow an aggregate summary of my statistics (counts and dates, no message text) "
    "to be sent to the AI provider to write the narrative."
)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"https?://\S+|www\.\S+")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")


def redact(text: str) -> str:
    """Remove emails, URLs and phone-like numbers from free text."""
    out = _EMAIL.sub("[email]", str(text or ""))
    out = _URL.sub("[link]", out)
    out = _PHONE.sub("[number]", out)
    return out


def mask_name(name: str) -> str:
    parts = [p for p in str(name or "").split() if p]
    if not parts:
        return "-"
    return " ".join(p[0].upper() + "." for p in parts[:2])


# --------------------------------------------------------------------------- logging
_SECRET_PATTERNS = [
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?i)((?:access_token|client_secret|api_key|code)=)[^&\s]+"),
    re.compile(r"gsk_[A-Za-z0-9]+"),
]


class RedactingFilter(logging.Filter):
    """Defence in depth: scrub anything that looks like a credential from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pat in _SECRET_PATTERNS:
            msg = pat.sub(lambda m: (m.group(1) if m.groups() else "") + "[redacted]", msg)
        record.msg, record.args = msg, ()
        return True


def get_logger(name: str = "linkedin_wrapped") -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(f, RedactingFilter) for f in logger.filters):
        logger.addFilter(RedactingFilter())
    if not logger.handlers and not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO)
    return logger


# --------------------------------------------------------------------------- session
def delete_session_data(state: MutableMapping) -> int:
    """Remove everything this app stored in the session. Returns number of keys removed."""
    keys = list(state.keys())
    for k in keys:
        try:
            del state[k]
        except KeyError:
            pass
    return len(keys)
