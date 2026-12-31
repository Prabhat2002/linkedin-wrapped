"""READ-ONLY LinkedIn inbox reader that runs on the user's own computer.

A real Chrome window opens; the USER logs in (this program never sees the password) and the saved
browser profile keeps the session on this machine only. Nothing is sent, posted or changed.

Run as a subprocess by the app:
    python -m local.linkedin_reader --out result.json [--login-only] [--since YYYY-MM-DD] [--max-threads N]

Progress is printed as lines:  PROGRESS {"msg": "...", ...}
"""
from __future__ import annotations

import argparse
import base64
import json
import random
import sys
import time
from datetime import date, datetime
from pathlib import Path

if __package__ in (None, ""):  # allow `python local/linkedin_reader.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local.parser import parse_thread_text  # noqa: E402

DEFAULT_PROFILE = Path.home() / ".linkedin_recap" / "chrome-profile"
LOGIN_TIMEOUT_S = 300
ITEM_SEL = 'li.msg-conversation-listitem, li[class*="msg-conversation-listitem"]'
THREAD_SEL = ".msg-s-message-list-content, .msg-s-message-list, [class*='msg-s-message-list']"
OLDER_STOP = 3  # stop after this many consecutive threads entirely older than --since


def emit(msg: str, **extra) -> None:
    print("PROGRESS " + json.dumps({"msg": msg, **extra}), flush=True)


def _logged_in(page) -> bool:
    url = page.url
    return "linkedin.com" in url and not any(k in url for k in ("/login", "/uas/", "/checkpoint", "/authwall", "/signup"))


def ensure_login(page) -> None:
    page.goto("https://www.linkedin.com/messaging/", wait_until="domcontentloaded")
    page.wait_for_timeout(3000)
    if _logged_in(page):
        return
    emit("Please log in to LinkedIn in the Chrome window that just opened...", need_login=True)
    deadline = time.time() + LOGIN_TIMEOUT_S
    while time.time() < deadline:
        page.wait_for_timeout(2000)
        try:
            if _logged_in(page):
                page.goto("https://www.linkedin.com/messaging/", wait_until="domcontentloaded")
                page.wait_for_timeout(3000)
                return
        except Exception:  # window closed / navigating
            pass
    raise SystemExit("LOGIN_TIMEOUT")


def read_identity(page) -> dict:
    """Name + photo of the logged-in member from the top-bar avatar (best effort)."""
    info: dict = {}
    try:
        img = page.locator("img.global-nav__me-photo").first
        info["name"] = (img.get_attribute("alt", timeout=4000) or "").strip()
        src = img.get_attribute("src", timeout=4000)
        if src:
            resp = page.context.request.get(src, timeout=8000)
            if resp.ok:
                info["photo_b64"] = base64.b64encode(resp.body()).decode()
    except Exception:
        pass
    return info


def read_threads(page, since: date | None, max_threads: int) -> list[dict]:
    threads: list[dict] = []
    older = 0
    i = 0
    stalls = 0
    today = date.today()
    while i < max_threads:
        count = page.locator(ITEM_SEL).count()
        if i >= count:  # load more of the conversation list
            page.locator(ITEM_SEL).last.scroll_into_view_if_needed(timeout=5000)
            page.evaluate("""() => { const el = document.querySelector('.msg-conversations-container__conversations-list, [class*="conversations-list"]'); if (el) el.scrollTop = el.scrollHeight; }""")
            page.wait_for_timeout(1500 + int(random.random() * 900))
            stalls = stalls + 1 if page.locator(ITEM_SEL).count() == count else 0
            if stalls >= 3:
                break
            continue
        try:
            item = page.locator(ITEM_SEL).nth(i)
            item.scroll_into_view_if_needed(timeout=5000)
            list_text = " ".join((item.inner_text(timeout=5000) or "").split())
            item.click(timeout=8000)
            page.wait_for_timeout(1500 + int(random.random() * 1300))
            text = page.evaluate("(sel) => { const c = document.querySelector(sel); return c ? c.innerText : ''; }", THREAD_SEL)
            threads.append({"index": i, "list": list_text, "thread": text})
            if since is not None:
                msgs = parse_thread_text(text, today)
                if msgs and max(m["dt"] for m in msgs).date() < since:
                    older += 1
                    if older >= OLDER_STOP:
                        break
                elif msgs:
                    older = 0
        except Exception as exc:  # one bad conversation must not stop the run
            threads.append({"index": i, "error": type(exc).__name__})
        i += 1
        if i % 10 == 0:
            emit(f"Read {i} conversations...", done=i)
    return threads


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--profile", default=str(DEFAULT_PROFILE))
    ap.add_argument("--login-only", action="store_true")
    ap.add_argument("--since", default="")
    ap.add_argument("--max-threads", type=int, default=400)
    a = ap.parse_args(argv)
    since = datetime.strptime(a.since, "%Y-%m-%d").date() if a.since else None

    from playwright.sync_api import sync_playwright

    Path(a.profile).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(a.profile, channel="chrome", headless=False, viewport=None)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            ensure_login(page)
            emit("Logged in.")
            result: dict = {"identity": read_identity(page)}
            if not a.login_only:
                emit("Reading your conversations (read-only)...")
                result["threads"] = read_threads(page, since, a.max_threads)
                emit(f"Done: {len(result['threads'])} conversations.", done=len(result["threads"]))
            Path(a.out).write_text(json.dumps(result), encoding="utf-8")
        finally:
            ctx.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
