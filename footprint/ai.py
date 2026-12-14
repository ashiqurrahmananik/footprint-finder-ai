"""Optional LLM summary (Groq / Gemini / OpenAI) using only stdlib HTTP.

Bring your own free key (any of these work):
  GROQ_API_KEY    - https://console.groq.com  (free tier)
  GEMINI_API_KEY  - https://aistudio.google.com/apikey (free tier)
  OPENAI_API_KEY  - https://platform.openai.com/api-keys

If no key is set, returns None and callers fall back to summary.local_summary().
The prompt is deliberately constrained: the model may only use the public
findings handed to it - no inventing profiles, no personal data beyond them.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

SYSTEM_PROMPT = (
    "You are a privacy auditor writing a self-audit summary for the owner of a "
    "public username. You are given ONLY public profile URLs that a scanner "
    "already detected - do not invent profiles, people, locations, employers or "
    "any facts not in that list. Write concise markdown with sections: "
    "'Persona snapshot', 'How findable is this handle?', 'Top 3 risks', "
    "'Do this week'. Be concrete about cross-platform linkage. Never suggest "
    "investigating other people without consent."
)


def _post_json(url: str, payload: dict, headers: dict, timeout: float = 45.0) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _via_groq(user_msg: str, key: str) -> str:
    data = _post_json(
        "https://api.groq.com/openai/v1/chat/completions",
        {"model": "llama-3.3-70b-versatile",
         "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": user_msg}],
         "temperature": 0.4},
        {"Authorization": f"Bearer {key}"},
    )
    return data["choices"][0]["message"]["content"].strip()


def _via_openai(user_msg: str, key: str) -> str:
    data = _post_json(
        "https://api.openai.com/v1/chat/completions",
        {"model": "gpt-4o-mini",
         "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": user_msg}],
         "temperature": 0.4},
        {"Authorization": f"Bearer {key}"},
    )
    return data["choices"][0]["message"]["content"].strip()


def _via_gemini(user_msg: str, key: str) -> str:
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"gemini-2.0-flash:generateContent?key={key}")
    data = _post_json(
        url,
        {"systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
         "contents": [{"parts": [{"text": user_msg}]}],
         "generationConfig": {"temperature": 0.4}},
        {},
    )
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


PROVIDERS = [("Groq", "GROQ_API_KEY", _via_groq),
             ("Gemini", "GEMINI_API_KEY", _via_gemini),
             ("OpenAI", "OPENAI_API_KEY", _via_openai)]


def configured_provider(env: dict | None = None) -> tuple[str, str] | None:
    env = os.environ if env is None else env
    for name, var, _fn in PROVIDERS:
        if env.get(var):
            return name, env[var]
    return None


def ai_summary(report: dict, scores: dict, env: dict | None = None) -> tuple[str | None, str]:
    """Return (summary, provider_name) or (None, reason)."""
    found_cfg = configured_provider(env)
    if not found_cfg:
        return None, "No API key configured (GROQ_API_KEY / GEMINI_API_KEY / OPENAI_API_KEY)"
    provider_name, key = found_cfg
    fn = dict((n, f) for n, _v, f in PROVIDERS)[provider_name]

    listing = "\n".join(
        f"- {r['site']} ({r['category']}, sensitivity {r['sensitivity']}): {r['url']}"
        for r in report.get("found", [])
    ) or "(no profiles found)"
    user_msg = (
        f"Username: @{report.get('username')}\n"
        f"Checked {report.get('checked')} sites, found {report.get('found_count')} public profiles, "
        f"{report.get('unknown_count')} could not be verified automatically.\n"
        f"Heuristic privacy score: {scores['risk_score']}/100 ({scores['grade']}), "
        f"identity linkage: {scores['identity_linkage']}.\n\nDetected public profiles:\n{listing}"
    )
    try:
        return fn(user_msg, key), provider_name
    except Exception as exc:  # network, quota, bad key - caller falls back gracefully
        return None, f"{provider_name} failed: {type(exc).__name__}: {exc}"
