"""
Application Settings
────────────────────
Loaded from environment variables and an optional ``.env`` file.
All settings have safe defaults so the service starts without any configuration.

LLM Settings Quick Reference
-----------------------------
  LLM_PROVIDER          "openai" | "mock"   (default: "mock")
  LLM_MODEL             Model name           (default: "gpt-4o-mini")
  LLM_API_KEY           OpenAI API key       (default: "")
  LLM_BASE_URL          Alternate base URL   (default: "" → api.openai.com)
  LLM_TEMPERATURE       Sampling temperature (default: 0.1)
  LLM_MAX_TOKENS        Max completion tokens(default: 2048)
  LLM_MAX_RETRIES       Retry count          (default: 3)
  LLM_REQUEST_TIMEOUT   HTTP timeout (s)     (default: 30.0)
  LLM_TOKEN_BUDGET      Max tokens / invst.  (default: 0 = unlimited)

OpenAI-Compatible Endpoints (set LLM_BASE_URL):
  Ollama (local)    : http://localhost:11434/v1
  Groq              : https://api.groq.com/openai/v1
  Together AI       : https://api.together.xyz/v1
  Anyscale          : https://api.endpoints.anyscale.com/v1
  Azure OpenAI      : https://<resource>.openai.azure.com/openai/deployments/<deploy>
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── service ───────────────────────────────────────────────────────────────
    app_name: str  = "IncidentAI Agent Service"
    host:     str  = "0.0.0.0"
    port:     int  = 8000
    debug:    bool = False

    # ── backend API ───────────────────────────────────────────────────────────
    backend_base_url: str = "http://localhost:8080/api"

    # ── LLM provider ──────────────────────────────────────────────────────────
    llm_provider: str = "mock"        # "openai" | "mock"
    llm_model:    str = "gpt-4o-mini" # OpenAI model or local model name

    llm_api_key:  str = ""            # sk-... for OpenAI; can be "ollama" for local
    llm_base_url: str = ""            # leave blank for api.openai.com

    # ── LLM generation ────────────────────────────────────────────────────────
    llm_temperature:     float = 0.1   # low temp → deterministic structured output
    llm_max_tokens:      int   = 2048
    llm_max_retries:     int   = 3
    llm_request_timeout: float = 30.0

    # Token budget per investigation (0 = unlimited)
    llm_token_budget: int = 0

    # ── CORS ──────────────────────────────────────────────────────────────────
    # Comma-separated list of allowed origins, e.g. "https://app.example.com"
    # Leave empty to use the defaults set in main.py (localhost origins)
    cors_allowed_origins_raw: str = ""

    @property
    def cors_allowed_origins(self) -> list[str]:
        if not self.cors_allowed_origins_raw:
            return []
        return [o.strip() for o in self.cors_allowed_origins_raw.split(",") if o.strip()]

    # ── observability ─────────────────────────────────────────────────────────
    otel_service_name:       str = "incident-ai-agent-service"
    otel_exporter_endpoint:  str = ""


settings = Settings()
