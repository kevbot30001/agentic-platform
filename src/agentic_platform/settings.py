from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str = "development"
    public_base_url: str = "https://localhost"
    database_url: str = (
        "postgresql+asyncpg://agentic_platform:change-me@localhost:5432/agentic_platform"
    )
    auth_mode: str = "oidc"
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    secrets_dir: Path = Path("/run/secrets")
    session_cookie_name: str = "agentic_session"
    session_cookie_secure: bool = True
    enable_docs: bool = True
    agent_request_timeout_seconds: float = 10.0
    agent_endpoints: dict[str, str] = field(default_factory=dict)

    @property
    def auth_disabled_for_local_dev(self) -> bool:
        return self.auth_mode == "disabled-local" and self.environment in {"development", "test"}

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            environment=os.environ.get("AGENTIC_ENVIRONMENT", "development"),
            public_base_url=os.environ.get("AGENTIC_PUBLIC_BASE_URL", "https://localhost"),
            database_url=os.environ.get(
                "AGENTIC_DATABASE_URL",
                "postgresql+asyncpg://agentic_platform:change-me@localhost:5432/agentic_platform",
            ),
            auth_mode=os.environ.get("AGENTIC_AUTH_MODE", "oidc"),
            oidc_issuer=os.environ.get("AGENTIC_OIDC_ISSUER", ""),
            oidc_client_id=os.environ.get("AGENTIC_OIDC_CLIENT_ID", ""),
            secrets_dir=Path(os.environ.get("AGENTIC_SECRETS_DIR", "/run/secrets")),
            session_cookie_secure=os.environ.get("AGENTIC_SESSION_COOKIE_SECURE", "true").lower()
            in {"1", "true", "yes", "on"},
            enable_docs=os.environ.get("AGENTIC_ENABLE_DOCS", "true").lower()
            in {"1", "true", "yes", "on"},
            agent_endpoints=json.loads(os.environ.get("AGENTIC_AGENT_ENDPOINTS", "{}")),
        )
