"""Optional AI provider.

Configured only through environment variables:

    MEMVITALS_AI_BASE_URL   e.g. http://127.0.0.1:11434/v1  (Ollama)
                             or https://api.openai.com/v1
    MEMVITALS_AI_MODEL      model name
    MEMVITALS_AI_API_KEY    key, if the endpoint needs one

The key is read from the environment at call time. It is never stored in
the repo, never written to disk by this app, and never sent to the browser.

The provider has exactly one job: write a short narrative assessment of the
deterministic findings. All findings, scores, and counts always come from
the deterministic engine. If the provider is not configured or the call
fails, the app works identically and simply has no AI narrative.
"""

import json
import os
import urllib.request


def configured():
    return bool(os.environ.get("MEMVITALS_AI_BASE_URL") and os.environ.get("MEMVITALS_AI_MODEL"))


def ai_assessment(findings, dataset_name):
    if not configured():
        return None
    base = os.environ["MEMVITALS_AI_BASE_URL"].rstrip("/")
    model = os.environ["MEMVITALS_AI_MODEL"]
    key = os.environ.get("MEMVITALS_AI_API_KEY", "")
    summary = {
        "dataset": dataset_name,
        "total_memories": findings["total"],
        "health_score": findings["health"]["score"],
        "duplicate_pairs": len(findings["duplicates"]),
        "possible_contradictions": len(findings["contradictions"]),
        "outdated": len(findings["stale"]),
        "pollution_flags": len(findings["pollution"]),
    }
    prompt = (
        "You are reviewing deterministic findings from a memory inspection tool. "
        "Write a short, plain assessment (120 words at most) of this agent memory "
        "dataset for its developer. Do not invent numbers; use only these figures: "
        + json.dumps(summary)
        + ". Remind the reader the findings are potential issues for review, not verified facts."
    )
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }).encode("utf-8")
    req = urllib.request.Request(base + "/chat/completions", data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
