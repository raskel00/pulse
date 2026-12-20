"""Appel au modèle de langage (API Gemini, offre gratuite), sans dépendance externe."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.6-flash"


class LLMError(RuntimeError):
    pass


def generate_json(prompt: str, *, model: str | None = None, retries: int = 3) -> dict:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMError("La clé GEMINI_API_KEY n'est pas configurée.")
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }).encode()
    request = urllib.request.Request(
        API.format(model=model or os.getenv("PULSE_LLM_MODEL", DEFAULT_MODEL)),
        data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (URL fixe, https)
                payload = json.load(response)
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except urllib.error.HTTPError as error:
            # 429 = quota gratuit atteint pour la minute : on attend puis on réessaie.
            if error.code in (429, 500, 503) and attempt < retries - 1:
                time.sleep(2 ** attempt * 5)
                continue
            raise LLMError(f"Le modèle n'a pas répondu (HTTP {error.code}).") from error
        except (TimeoutError, urllib.error.URLError) as error:
            if attempt < retries - 1:
                time.sleep(5)
                continue
            raise LLMError("Le modèle a mis trop de temps à répondre.") from error
        except (KeyError, IndexError, json.JSONDecodeError) as error:
            if attempt < retries - 1:
                continue
            raise LLMError("Réponse du modèle illisible.") from error
    raise LLMError("Le modèle n'a pas répondu.")
