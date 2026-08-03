from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "ask-summit-2026"

    four_geeks_api_key: str = Field(default="", repr=False)
    four_geeks_models_url: str = "https://llm.4geeks.ai/v1/models"

    embedding_url: str = "https://llm.4geeks.ai/v1/embeddings"
    embedding_model: str = "downtown-miami/openrouter/perplexity/pplx-embed-v1-0.6b"

    generation_url: str = "https://llm.4geeks.ai/v1/chat/completions"
    generation_model: str = "downtown-miami/openrouter/deepseek/deepseek-v4-flash"
    embedding_vector_size: int = Field(default=1024, gt=0)
    provider_timeout_seconds: float = Field(default=45.0, gt=0)

    retrieval_k: int = Field(default=5, ge=1, le=20)
    retrieval_min_score: float = Field(default=0.35, ge=-1, le=1)
    rag_debug: bool = False

    knowledge_base_path: Path = Path("data/knowledge-base")
    agent_checkpoint_path: Path = Path(".runtime/agent-checkpoints.sqlite3")
    agent_trace_path: Path = Path(".runtime/agent-traces.sqlite3")
    guardrail_audit_path: Path = Path(".runtime/guardrail-audit.sqlite3")
    memory_db_path: Path = Path(".runtime/agent-memory.sqlite3")
    memory_max_entries: int = Field(default=20, ge=1, le=100)
    memory_ttl_days: int = Field(default=90, ge=1, le=365)
    operations_url: str = "http://127.0.0.1:8001"
    operations_timeout_seconds: float = Field(default=4.0, ge=3.0, le=5.0)
    operations_db_path: Path = Path(".runtime/operations.sqlite3")
    operations_incidents_seed_path: Path = Path("data/operations/incidents.json")
    operations_inventory_seed_path: Path = Path("data/operations/inventory.json")

    mcp_url: str = "http://127.0.0.1:8002/mcp"
    mcp_resource_url: str = "http://127.0.0.1:8002/mcp"
    mcp_auth_issuer: str = "http://127.0.0.1:8080/realms/ask-summit"
    mcp_token_url: str = "http://127.0.0.1:8080/realms/ask-summit/protocol/openid-connect/token"
    mcp_agent_client_id: str = "ask-summit-agent"
    mcp_agent_client_secret: str = Field(default="", repr=False)
    mcp_operator_client_secret: str = Field(default="", repr=False)
    mcp_agent_scopes: str = "incidents:read inventory:read"
    mcp_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    mcp_audit_path: Path = Path(".runtime/mcp-audit.sqlite3")

    @model_validator(mode="after")
    def models_must_be_different(self) -> "Settings":
        if self.embedding_model == self.generation_model:
            raise ValueError("Embedding and generation model IDs must be different")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
