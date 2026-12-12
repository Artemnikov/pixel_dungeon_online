import asyncio
import io
import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.api.routes import (
    ClientErrorRequest,
    _reset_client_error_rate_limits,
    report_client_error,
)


@pytest.fixture(autouse=True)
def reset_rate_limits():
    _reset_client_error_rate_limits()
    yield
    _reset_client_error_rate_limits()


def _mock_ok_response():
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.__enter__.return_value = mock_resp
    return mock_resp


@patch("urllib.request.urlopen")
def test_client_error_sends_html_escaped_telegram_message(mock_urlopen, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    mock_urlopen.return_value = _mock_ok_response()

    req = ClientErrorRequest(
        source="window.error",
        message="TypeError: cannot read <anonymous> & foo",
        stack="Error: boom\n    at <anonymous>:1:10 & bar",
        component_stack="\n    in <App /> & <Root>",
        url="https://example.com/?a=1&b=2",
        user_agent="TestAgent <1.0> & Co",
        version="1.7.0",
        context="main.js:10:5 <ctx>",
    )

    res = asyncio.run(report_client_error(req))

    assert res == {"success": True}
    assert mock_urlopen.call_count == 1
    sent_req = mock_urlopen.call_args.args[0]
    assert sent_req.full_url == "https://api.telegram.org/botfake_token/sendMessage"
    payload = json.loads(sent_req.data.decode("utf-8"))
    assert payload["chat_id"] == "123456"
    assert payload["parse_mode"] == "HTML"
    text = payload["text"]
    assert len(text) <= 4000
    assert "&lt;anonymous&gt;" in text
    assert "&amp;" in text
    assert "<anonymous>" not in text
    assert "&lt;App /&gt;" in text
    assert "a=1&amp;b=2" in text
    assert "TestAgent &lt;1.0&gt; &amp; Co" in text
    assert "main.js:10:5 &lt;ctx&gt;" in text


@patch("urllib.request.urlopen")
def test_client_error_deduplication_within_window(mock_urlopen, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    mock_urlopen.return_value = _mock_ok_response()

    now = [100.0]
    monkeypatch.setattr("app.api.routes.time.monotonic", lambda: now[0])

    first = ClientErrorRequest(source="window.error", message="Same crash message")
    dup = ClientErrorRequest(source="window.error", message="Same crash message")
    other = ClientErrorRequest(source="window.error", message="Different crash message")

    res1 = asyncio.run(report_client_error(first))
    now[0] = 110.0
    res2 = asyncio.run(report_client_error(dup))
    res3 = asyncio.run(report_client_error(other))

    assert res1 == {"success": True}
    assert res2 == {"success": True, "deduplicated": True}
    assert res3 == {"success": True}
    assert mock_urlopen.call_count == 2

    now[0] = 161.0
    res4 = asyncio.run(report_client_error(dup))
    assert res4 == {"success": True}
    assert mock_urlopen.call_count == 3


@patch("urllib.request.urlopen")
def test_client_error_global_rate_limit(mock_urlopen, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    mock_urlopen.return_value = _mock_ok_response()

    now = [200.0]
    monkeypatch.setattr("app.api.routes.time.monotonic", lambda: now[0])

    for i in range(20):
        res = asyncio.run(report_client_error(ClientErrorRequest(source="window.error", message=f"err-{i}")))
        assert res == {"success": True}

    suppressed = asyncio.run(report_client_error(ClientErrorRequest(source="window.error", message="err-20")))
    assert suppressed == {"success": True, "deduplicated": True}
    assert mock_urlopen.call_count == 20


@patch("urllib.request.urlopen")
def test_client_error_missing_env_vars_returns_200_false(mock_urlopen, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)

    req = ClientErrorRequest(source="ErrorBoundary", message="Something failed")
    res = asyncio.run(report_client_error(req))

    assert res["success"] is False
    assert "not configured" in res["detail"]
    assert not mock_urlopen.called


def test_client_error_empty_message_returns_400(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")

    req = ClientErrorRequest(source="window.error", message="   \n\t  ")
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(report_client_error(req))

    assert exc_info.value.status_code == 400
    assert "cannot be empty" in exc_info.value.detail


@patch("urllib.request.urlopen")
def test_client_error_truncates_huge_stack_under_4000_chars(mock_urlopen, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    mock_urlopen.return_value = _mock_ok_response()

    huge_stack = "\n".join(f"    at <fn_{i}> (bundle.js:{i}:1) & extra" for i in range(500))
    huge_comp = "\n".join(f"    in <Component_{i} />" for i in range(500))
    req = ClientErrorRequest(
        source="ErrorBoundary",
        message="Render failure " + ("x" * 1500),
        stack=huge_stack,
        component_stack=huge_comp,
        url="https://example.com/game",
        user_agent="Mozilla/5.0",
        version="1.7.0",
    )

    res = asyncio.run(report_client_error(req))

    assert res == {"success": True}
    sent_req = mock_urlopen.call_args.args[0]
    payload = json.loads(sent_req.data.decode("utf-8"))
    text = payload["text"]
    assert len(text) <= 4000
    assert text.count("<pre>") == text.count("</pre>")
    assert "<fn_" not in text


@patch("urllib.request.urlopen")
def test_client_error_telegram_http_error_raises_502(mock_urlopen, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    mock_urlopen.side_effect = urllib.error.HTTPError(
        url="https://api.telegram.org/botfake_token/sendMessage",
        code=400,
        msg="Bad Request",
        hdrs=None,
        fp=io.BytesIO(b'{"description":"bad html"}'),
    )

    req = ClientErrorRequest(source="window.error", message="Crash")
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(report_client_error(req))

    assert exc_info.value.status_code == 502
