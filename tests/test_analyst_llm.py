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


def test_summary_uses_the_actual_result():
    import pandas as pd
    from pulse_analyst.agent import Answer, summarize

    seen = []

    def fake_llm(prompt):
        seen.append(prompt)
        return {"answer": "C'est le canal WhatsApp, avec 15,5 % d'échecs."}

    answer = Answer(question="Quel canal échoue le plus ?", data=pd.DataFrame({"canal": ["WhatsApp", "Site"], "taux": [15.5, 12.0]}))
    assert summarize(answer, llm=fake_llm).startswith("C'est le canal WhatsApp")
    assert "WhatsApp,15.5" in seen[0]


def test_summary_falls_back_without_model():
    import pandas as pd
    from pulse_analyst.agent import Answer, summarize
    from pulse_analyst.llm import LLMError

    def broken(prompt):
        raise LLMError("quota")

    answer = Answer(question="Combien ?", data=pd.DataFrame({"nombre_total": [42]}))
    assert summarize(answer, llm=broken) == "Nombre total : 42"
    assert summarize(Answer(question="?", data=pd.DataFrame({"a": []})), llm=broken).startswith("Aucune donnée")
