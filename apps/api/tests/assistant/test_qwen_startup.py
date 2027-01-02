from types import SimpleNamespace

import httpx
import pytest

from app.adapters.llm import local_qwen
from app.core.config import settings


@pytest.fixture
def windows_dev(monkeypatch):
    monkeypatch.setattr(local_qwen, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "qwen_autostart", True)
    monkeypatch.setattr(settings, "qwen_port", 11436)
    monkeypatch.setattr(local_qwen, "time", SimpleNamespace(monotonic=local_qwen.time.monotonic, sleep=lambda _: None))


def test_cold_start_waits_for_model_before_sending_request(windows_dev, monkeypatch):
    starts = []
    requests = []
    health = iter([None, 503, 200, 200])

    def send(self, request):
        requests.append(request.url.path)
        if request.url.path == "/health":
            assert not request.content and "authorization" not in request.headers
            code = next(health)
            if code is None:
                raise httpx.ConnectError("offline", request=request)
            return httpx.Response(code, json={"status": "ok" if code == 200 else "loading"})
        return httpx.Response(200, json={})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    monkeypatch.setattr(local_qwen, "_launch", lambda port: starts.append(port) or SimpleNamespace(poll=lambda: None))
    with local_qwen.qwen_client(30) as client:
        for _ in range(2):
            client.post("http://127.0.0.1:11436/v1/chat/completions", json={"messages": []})
    assert starts == [11436]
    assert requests == ["/health"] * 3 + ["/v1/chat/completions", "/health", "/v1/chat/completions"]


@pytest.mark.parametrize(
    "platform,env,enabled",
    [
        ("linux", "development", True),
        ("win32", "production", True),
        ("win32", "staging", True),
        ("win32", "test", True),
        ("win32", "development", False),
    ],
)
def test_autostart_is_limited_to_windows_development(windows_dev, monkeypatch, platform, env, enabled):
    monkeypatch.setattr(local_qwen.sys, "platform", platform)
    monkeypatch.setattr(settings, "app_env", env)
    monkeypatch.setattr(settings, "qwen_autostart", enabled)
    with local_qwen.qwen_client(30) as client:
        assert not client.event_hooks["request"]


def test_failed_launcher_does_not_retry_or_send_prompt(windows_dev, monkeypatch):
    starts = []

    def offline(self, request):
        assert request.url.path == "/health"
        raise httpx.ConnectError("offline", request=request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", offline)
    monkeypatch.setattr(local_qwen, "_launch", lambda port: starts.append(port) or SimpleNamespace(poll=lambda: 1))
    with local_qwen.qwen_client(30) as client, pytest.raises(httpx.ConnectError):
        client.post("http://127.0.0.1:11436/v1/chat/completions", json={})
    assert starts == [11436]
