"""Start an installed local model on first use in Windows development."""

import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

from app.core.config import settings

_SCRIPT = Path(__file__).resolve().parents[5] / "scripts" / "start-qwen.ps1"
_LOCK = threading.Lock()
_LOG = logging.getLogger(__name__)


def _launch(port: int) -> subprocess.Popen:
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.Popen(
        [str(shell), "-NoProfile", "-NonInteractive", "-File", str(_SCRIPT), "-InstalledOnly", "-Port", str(port)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def _ensure_ready(request: httpx.Request) -> None:
    port = settings.qwen_port
    if request.url.host != "127.0.0.1" or request.url.port != port or request.url.scheme != "http":
        return

    # A cold start can take several seconds. Concurrent turns share one launch.
    with _LOCK, httpx.Client(timeout=4, trust_env=False, follow_redirects=False) as probe:
        deadline = time.monotonic() + min(120, settings.qwen_timeout_seconds)
        process = None
        while time.monotonic() < deadline:
            try:
                response = probe.get(f"http://127.0.0.1:{port}/health")
                if response.is_success and response.json().get("status") == "ok":
                    return
                if response.status_code != 503:
                    break
            except httpx.ConnectError:
                if process is None:
                    try:
                        process = _launch(port)
                    except OSError:
                        _LOG.warning("Could not start the installed Qwen runtime.")
                        break
                elif process.poll() is not None:
                    break
            except (httpx.HTTPError, ValueError, AttributeError):
                break
            time.sleep(0.5)

    _LOG.warning("Local Qwen is unavailable. Check scripts/start-qwen.ps1 and QWEN_PORT.")
    raise httpx.ConnectError("Local Qwen is unavailable", request=request)


def qwen_client(timeout: float) -> httpx.Client:
    auto = sys.platform == "win32" and settings.normalized_app_env == "development" and settings.qwen_autostart
    return httpx.Client(
        timeout=timeout,
        trust_env=False,
        follow_redirects=False,
        event_hooks={"request": [_ensure_ready]} if auto else {},
    )
