"""Local mode: run the Playwright reader on THIS computer (never on a server) and load its result."""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from config.settings import Settings
from connectors.data_normalizer import Dataset, finalize_dataset
from local.linkedin_reader import DEFAULT_PROFILE
from local.parser import threads_to_dataset

ROOT = Path(__file__).resolve().parents[1]
MAX_RUN_SECONDS = 25 * 60


class LocalReadError(Exception):
    """User-presentable failure of the local reader."""


def profile_dir(settings: Settings) -> Path:
    return Path(settings.local_profile) if settings.local_profile else DEFAULT_PROFILE


def forget_login(settings: Settings) -> bool:
    """Delete the saved Chrome session (cookies) kept on this computer."""
    d = profile_dir(settings)
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
        return True
    return False


def run_reader(settings: Settings, *, login_only: bool, since: date | None = None, max_threads: int = 400,
               on_progress=lambda msg: None) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="lw_reader_"))
    out = tmp / "result.json"
    cmd = [sys.executable, "-m", "local.linkedin_reader", "--out", str(out), "--profile", str(profile_dir(settings)),
           "--max-threads", str(max_threads)]
    if login_only:
        cmd.append("--login-only")
    if since:
        cmd += ["--since", since.isoformat()]
    try:
        proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace")
        tail = ""
        for line in proc.stdout:  # type: ignore[union-attr]
            if line.startswith("PROGRESS "):
                try:
                    on_progress(json.loads(line[9:]).get("msg", ""))
                except ValueError:
                    pass
            elif line.strip():
                tail = line.strip()[-200:]
        try:
            proc.wait(timeout=MAX_RUN_SECONDS)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise LocalReadError("Reading took too long and was stopped.")
        if proc.returncode != 0 or not out.exists():
            if "LOGIN_TIMEOUT" in tail:
                raise LocalReadError("LinkedIn login was not completed in time. Please try again.")
            if "Executable doesn't exist" in tail or "chrome" in tail.lower() and "not found" in tail.lower():
                raise LocalReadError("Google Chrome was not found on this computer.")
            raise LocalReadError("The LinkedIn reader stopped unexpectedly. Close other Chrome windows that use the "
                                 "same profile and try again.")
        return json.loads(out.read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # private messages never stay on disk


def identity_dataset(identity: dict) -> Dataset:
    name = (identity.get("name") or "").strip()
    parts = name.split(" ", 1)
    ds = Dataset(profile={"first_name": parts[0], "last_name": parts[1] if len(parts) > 1 else ""} if name else {},
                 sources=["LinkedIn login (this computer)"], owner_name=name)
    if identity.get("photo_b64"):
        try:
            ds.photo_bytes = base64.b64decode(identity["photo_b64"])
        except ValueError:
            pass
    return finalize_dataset(ds)


def messages_dataset(result: dict, owner_hint: str) -> Dataset:
    return threads_to_dataset(result.get("threads", []), date.today(), owner_hint=owner_hint)
