"""Appel au modèle de langage (API Gemini, offre gratuite), sans dépendance externe."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Flash-Lite : rapide et le plus généreux en quota gratuit ; modifiable avec PULSE_LLM_MODEL.
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class LLMError(RuntimeError):
    pass


def generate_json(prompt: str, *, model: str | None = None, retries: int = 2) -> dict:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMError("La clé GEMINI_API_KEY n'est pas configurée.")
    config = {"temperature": 0, "responseMimeType": "application/json",
              # Réflexion réduite : une requête SQL n'en demande pas beaucoup, et la réponse arrive bien plus vite.
              "thinkingConfig": {"thinkingLevel": os.getenv("PULSE_LLM_THINKING", "low")}}
    url = API.format(model=model or os.getenv("PULSE_LLM_MODEL", DEFAULT_MODEL))
    for attempt in range(retries + 1):
        body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": config}).encode()
        request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(request, timeout=45) as response:  # noqa: S310 (URL fixe, https)
                payload = json.load(response)
            parts = payload["candidates"][0]["content"]["parts"]
            text = next(p["text"] for p in reversed(parts) if "text" in p and not p.get("thought"))
            return json.loads(text)
        except urllib.error.HTTPError as error:
            # 400 avec réglage de réflexion : modèle qui ne le connaît pas, on réessaie sans.
            if error.code == 400 and "thinkingConfig" in config and attempt < retries:
                config.pop("thinkingConfig")
                continue
            # 429 = quota gratuit atteint pour la minute : on attend puis on réessaie.
            if error.code in (429, 500, 503) and attempt < retries:
                time.sleep(2 ** attempt * 5)
                continue
            raise LLMError(f"Le modèle n'a pas répondu (HTTP {error.code}).") from error
        except (TimeoutError, urllib.error.URLError) as error:
            if attempt < retries:
                time.sleep(5)
                continue
            raise LLMError("Le modèle a mis trop de temps à répondre.") from error
        except (KeyError, IndexError, StopIteration, json.JSONDecodeError) as error:
            if attempt < retries:
                continue
            raise LLMError("Réponse du modèle illisible.") from error
    raise LLMError("Le modèle n'a pas répondu.")
