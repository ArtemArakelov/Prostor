"""Обёртка над API ИИ (только стандартная библиотека): Claude, Gemini, Groq, OpenRouter.
Нет ключа или связи — Простор работает по правилам."""
import json
import os
import re
import time
import urllib.error
import urllib.request

PROVIDERS = {
    "anthropic": {"keys": ["ANTHROPIC_API_KEY"], "url": "https://api.anthropic.com/v1/messages",
                  "model": "claude-sonnet-5-5"},
    "gemini": {"keys": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
               "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "model": "gemini-flash-latest"},
    "groq": {"keys": ["GROQ_API_KEY"], "url": "https://api.groq.com/openai/v1/chat/completions",
             "model": "openai/gpt-oss-120b"},
    "openrouter": {"keys": ["OPENROUTER_API_KEY"], "url": "https://openrouter.ai/api/v1/chat/completions",
                   "model": None},  # бесплатные модели меняются — задаётся через PROSTOR_MODEL
}


def _key(name):
    for k in PROVIDERS[name]["keys"]:
        v = os.environ.get(k, "").strip()
        if v:
            return v
    return ""


def _active():
    forced = os.environ.get("PROSTOR_PROVIDER", "").strip().lower()
    for name in ([forced] if forced in PROVIDERS else list(PROVIDERS)):
        key = _key(name)
        if key:
            return name, key
    return None, ""


def _model(name):
    return os.environ.get("PROSTOR_MODEL", "").strip() or PROVIDERS[name]["model"]


def enabled():
    return _active()[0] is not None


def describe():
    name, _ = _active()
    return f"{name}, {_model(name) or 'модель не задана'}" if name else ""


def ask(system, user, max_tokens=2000, timeout=45):
    name, key = _active()
    if not name:
        raise RuntimeError("не задан ключ API")
    model = _model(name)
    if not model:
        raise RuntimeError("для OpenRouter задайте PROSTOR_MODEL (бесплатная модель с суффиксом :free)")
    if name == "anthropic":
        body = {"model": model, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": user}]}
        headers = {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
    else:  # OpenAI-совместимый формат (Gemini, Groq, OpenRouter)
        body = {"model": model, "max_tokens": max(max_tokens, 2000),  # запас на «размышления» модели
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        headers = {"content-type": "application/json", "authorization": "Bearer " + key}
    headers["user-agent"] = "prostor-demo/1.0"  # некоторые API режут стандартный python-urllib
    req = urllib.request.Request(PROVIDERS[name]["url"], data=json.dumps(body).encode("utf-8"), headers=headers)
    data = None
    for attempt in range(3):  # бесплатные API часто отвечают 429/503 из-за нагрузки — пробуем ещё раз
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"ошибка API {e.code}: {e.read().decode('utf-8', 'replace')[:200]}")
        except Exception as e:  # нет сети, таймаут и т.д.
            raise RuntimeError(f"нет связи с API: {e}")
    if name == "anthropic":
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("неожиданный ответ API")


def parse_json_array(text):
    text = re.sub(r"```(?:json)?", "", text or "")
    a, b = text.find("["), text.rfind("]")
    if a == -1 or b <= a:
        raise ValueError("в ответе нет JSON-массива")
    return json.loads(text[a:b + 1])
