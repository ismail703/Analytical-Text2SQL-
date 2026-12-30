import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    llm_provider: str = os.getenv("LLM_PROVIDER", "groq")
    llm_model: str = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    llm_api_key: str = os.getenv("GROQ_API_KEY", "")
    llm_temperature: float = float(os.getenv("LLM_TEMPERATURE", "0"))
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "qwen3-embedding:0.6b")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    qdrant_url: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    pharmacy_database_url: str = os.getenv(
        "PHARMACY_DATABASE_URL", "postgresql://pharmacy_readonly:pharmacy_readonly_dev@localhost:5432/pharmacy"
    )
    chat_database_url: str = os.getenv(
        "CHAT_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/chat_history"
    )
    max_retries: int = min(3, max(0, int(os.getenv("MAX_RETRIES", "3"))))
    query_timeout_seconds: int = int(os.getenv("QUERY_TIMEOUT_SECONDS", "30"))
    query_row_limit: int = int(os.getenv("QUERY_ROW_LIMIT", "1000"))
    chart_row_limit: int = max(1, int(os.getenv("CHART_ROW_LIMIT", "200")))
    trace_sample_rows: int = max(1, int(os.getenv("TRACE_SAMPLE_ROWS", "3")))
    reference_date: str = os.getenv("REFERENCE_DATE", "2026-12-23")
    assets_dir: str = os.getenv("ASSETS_DIR", "assets")
    langfuse_public_key: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    langfuse_secret_key: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    langfuse_host: str = os.getenv("LANGFUSE_HOST") or os.getenv("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com"


settings = Settings()
