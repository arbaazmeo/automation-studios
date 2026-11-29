"""Check what a Groq or Gemini key can really use, without saving anything.

Providers retire models now and then (a model that worked last month answers 404 today).
This asks the provider itself: is the key accepted, which models does this account list, and
do the models set in Settings actually answer. The key is never returned, logged or put in
a message."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Literal

from studio.config import settings
from studio.net import USER_AGENT, error_detail

Provider = Literal["groq", "gemini"]
GROQ_URL = "https://api.groq.com/openai/v1"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
PING = "Reply with the single word OK."
MAX_LISTED = 40
_NOT_TEXT = re.compile(r"whisper|guard|tts|orpheus|embed|playai|image|live|audio|imagen|veo", re.I)


class Unreachable(Exception):
    """The provider couldn't be reached at all."""


def _http(method: str, url: str, headers: dict, body: dict | None = None) -> tuple[int, bytes]:
    """One web request. HTTP errors come back as (status, body); only a dead connection raises."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    for name, value in {
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
        **headers,
    }.items():
        request.add_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        raise Unreachable from None


def _json(raw: bytes) -> dict:
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def configured(provider: Provider) -> list[tuple[str, str]]:
    """(role, model id) as set in Settings, without empty or repeated entries."""
    pairs = (
        [("main", settings.groq_model), ("backup", settings.groq_backup_model)]
        if provider == "groq"
        else [("main", settings.gemini_model), ("backup", settings.gemini_backup_model)]
    )
    seen, out = set(), []
    for role, model in pairs:
        if model and model not in seen:
            seen.add(model)
            out.append((role, model))
    return out


def _key(provider: Provider) -> str:
    return settings.groq_api_key if provider == "groq" else settings.gemini_api_key


def _headers(provider: Provider) -> dict:
    key = _key(provider)
    return {"Authorization": f"Bearer {key}"} if provider == "groq" else {"x-goog-api-key": key}


def _list(provider: Provider) -> tuple[int, list[str]]:
    """(status, text-capable model ids this account lists)."""
    if provider == "groq":
        status, raw = _http("GET", f"{GROQ_URL}/models", _headers(provider))
        ids = [m.get("id", "") for m in _json(raw).get("data", []) if isinstance(m, dict)]
        return status, ids
    ids, token = [], ""
    for _ in range(5):  # (pages)
        query = {"pageSize": "100", **({"pageToken": token} if token else {})}
        status, raw = _http(
            "GET", f"{GEMINI_URL}/models?{urllib.parse.urlencode(query)}", _headers(provider)
        )
        data = _json(raw)
        if status != 200:
            return status, ids
        for m in data.get("models", []):
            if isinstance(m, dict) and "generateContent" in m.get("supportedGenerationMethods", []):
                ids.append(str(m.get("name", "")).removeprefix("models/"))
        token = data.get("nextPageToken", "")
        if not token:
            break
    return 200, ids


def _probe(provider: Provider, model: str) -> tuple[int, str]:
    """A tiny real request to this model: (status, plain-words detail)."""
    if provider == "groq":
        body = {
            "model": model,
            "messages": [{"role": "user", "content": PING}],
            "max_completion_tokens": 16,
        }
        status, raw = _http("POST", f"{GROQ_URL}/chat/completions", _headers(provider), body)
    else:
        body = {
            "contents": [{"parts": [{"text": PING}]}],
            "generationConfig": {"maxOutputTokens": 16},
        }
        status, raw = _http(
            "POST", f"{GEMINI_URL}/models/{model}:generateContent", _headers(provider), body
        )
    return status, "" if status == 200 else error_detail(raw)


def _safe(text: str, key: str) -> str:
    return text.replace(key, "***") if key else text


def check(provider: Provider, probe: bool = True) -> dict:
    """What this account can use. Never includes the key."""
    key = _key(provider)
    out: dict = {
        "provider": provider, "key_set": bool(key), "key_ok": None, "problem": "",
        "models": [], "available": [],
    }  # fmt: skip
    if not key:
        out["key_ok"] = False
        out["problem"] = "No key is set for this provider yet (add it above)."
        return out
    try:
        status, ids = _list(provider)
    except Unreachable:
        out["problem"] = "Can't reach the provider: check your internet connection."
        return out
    if status in (400, 401, 403):
        out["key_ok"] = False
        out["problem"] = "The provider didn't accept this key: check it, or make a new one."
        return out
    listed: set[str] | None = None
    if status == 200:
        out["key_ok"] = True
        listed = set(ids)
        usable = [m for m in ids if not _NOT_TEXT.search(m)]
        out["available"] = sorted(usable)[:MAX_LISTED]
    else:
        out["problem"] = f"The provider's model list answered {status}: try again later."
    for role, model in configured(provider):
        row = {"model": model, "role": role, "listed": None if listed is None else model in listed,
               "works": None, "detail": ""}  # fmt: skip
        if probe:
            try:
                code, detail = _probe(provider, model)
            except Unreachable:
                row["detail"] = "Can't reach the provider."
            else:
                row["works"] = code == 200
                row["detail"] = _safe(detail, key) if code != 200 else ""
                if code == 404:
                    row["detail"] = row["detail"] or "Not available to this account."
                elif code in (401, 403):
                    out["key_ok"] = False
                elif code == 429:
                    row["detail"] = "Its free limit is used up for now (the model itself exists)."
        out["models"].append(row)
    return out
