"""Configuration — everything comes from the environment, with safe local defaults.

AI settings follow the challenge spec exactly:
    LLM_BASE_URL  e.g. http://localhost:11434/v1   (Ollama / LM Studio / any
                  OpenAI Chat Completions compatible server)
    LLM_MODEL     e.g. llama3.1
    LLM_API_KEY   optional; some local servers do not need one
No provider or model is ever hardcoded.
"""

import os


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


DATABASE_URL = _env("DATABASE_URL", "sqlite:///./claims.db")
SECRET_KEY = _env("SECRET_KEY", "dev-only-secret-change-me-in-production")
ACCESS_TOKEN_EXPIRE_MINUTES = int(_env("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))

LLM_BASE_URL = _env("LLM_BASE_URL", "").rstrip("/")
LLM_MODEL = _env("LLM_MODEL", "")
LLM_API_KEY = _env("LLM_API_KEY", "")

# Import the sample CSVs automatically the first time the app starts with an
# empty database. Set to "0" to start with a truly empty database instead.
AUTO_SEED_SAMPLE = _env("ERISA_AUTO_SEED_SAMPLE", "1") != "0"
