import io
import json
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "analyst"))
from pulse_analyst import llm  # noqa: E402


def _ok(text):
    body = {"candidates": [{"content": {"parts": [{"text": "réflexion", "thought": True}, {"text": text}]}}]}
    return io.BytesIO(json.dumps(body).encode())


def test_retries_without_thinking_config_on_400(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    sent = []

    def fake_urlopen(request, timeout):
        config = json.loads(request.data)["generationConfig"]
        sent.append("thinkingConfig" in config)
        if "thinkingConfig" in config:
            raise urllib.error.HTTPError(request.full_url, 400, "bad", {}, None)
        return _ok('{"sql": "select 1"}')

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    assert llm.generate_json("q") == {"sql": "select 1"}
    assert sent == [True, False]


def test_skips_thought_parts(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda request, timeout: _ok('{"sql": "select 2"}'))
    assert llm.generate_json("q")["sql"] == "select 2"
