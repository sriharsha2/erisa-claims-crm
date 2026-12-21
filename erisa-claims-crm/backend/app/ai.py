"""AI features, via any OpenAI Chat Completions compatible server.

Configured only through the environment (LLM_BASE_URL / LLM_MODEL /
LLM_API_KEY) — no provider or model is hardcoded, so Ollama, LM Studio or
any compatible server works.

When no model server is configured or reachable, the endpoints answer with
a clear 503 and a human-readable explanation. We never fabricate a
summary and never fail silently.
"""

import httpx

from . import config


class AIUnavailable(Exception):
    """Raised when no summary can be produced; .detail is shown to the user."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def status() -> dict:
    """What the UI shows in the AI corner: configured or not, and why."""
    if not config.LLM_BASE_URL or not config.LLM_MODEL:
        return {
            "configured": False,
            "model": config.LLM_MODEL or None,
            "base_url": config.LLM_BASE_URL or None,
            "reachable": None,
            "detail": (
                "No model server is configured. Set LLM_BASE_URL and "
                "LLM_MODEL (for example, an Ollama server at "
                "http://localhost:11434/v1 with model llama3.1) to enable "
                "AI summaries."
            ),
        }
    return {
        "configured": True,
        "model": config.LLM_MODEL,
        "base_url": config.LLM_BASE_URL,
        "reachable": None,  # checked live by /api/ai/status when asked
        "detail": f"Model server configured: {config.LLM_MODEL} at {config.LLM_BASE_URL}.",
    }


def _headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if config.LLM_API_KEY:
        headers["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    return headers


def check_reachable(timeout: float = 3.0) -> bool:
    """A cheap liveness check: any HTTP response from the server counts
    as reachable (even a 404 — some servers have no GET route at /v1).

    trust_env=False: the model server is usually on localhost, and a
    machine-wide proxy must never intercept that traffic. (httpx also
    chokes on some no_proxy formats, e.g. bare IPv6 literals, so we do
    not let it read the proxy environment at all.)
    """
    try:
        response = httpx.get(
            config.LLM_BASE_URL, timeout=timeout, trust_env=False
        )
        return response.status_code < 500
    except Exception:
        return False


def generate(prompt: str, timeout: float = 60.0) -> str:
    """One chat completion. Raises AIUnavailable with a plain-language
    reason instead of ever returning invented text."""
    if not config.LLM_BASE_URL or not config.LLM_MODEL:
        raise AIUnavailable(
            "No model server is configured. Set LLM_BASE_URL and LLM_MODEL "
            "to enable AI summaries — nothing was generated."
        )
    url = f"{config.LLM_BASE_URL}/chat/completions"
    payload = {
        "model": config.LLM_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an assistant for a hospital claims recovery "
                    "team. Write plain, factual summaries for analysts. "
                    "Use only the facts given to you; never invent amounts, "
                    "dates, names or outcomes. If a fact is missing, say so."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    try:
        response = httpx.post(
            url, json=payload, headers=_headers(), timeout=timeout,
            trust_env=False,  # the model server is local; never proxy it
        )
    except (httpx.HTTPError, ValueError) as exc:
        raise AIUnavailable(
            f"The model server at {config.LLM_BASE_URL} could not be reached "
            f"({exc.__class__.__name__}). Check that it is running — nothing "
            f"was generated."
        ) from exc
    if response.status_code != 200:
        raise AIUnavailable(
            f"The model server answered with HTTP {response.status_code}. "
            f"Nothing was generated."
        )
    try:
        text = response.json()["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, ValueError) as exc:
        raise AIUnavailable(
            "The model server answered in a format we could not read. "
            "Nothing was generated."
        ) from exc
    if not text:
        raise AIUnavailable("The model server returned an empty reply.")
    return text
