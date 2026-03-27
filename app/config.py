"""
Configuration settings for node-local-agent-scheduler
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings"""

    # API Server
    api_host: str = "0.0.0.0"
    api_port: int = 8091

    # Neo4j
    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "12345analyzer"

    # OpenAI
    openai_api_key: str = ""
    openai_llm_model: str = "gpt-4o-mini"

    # Domain Layer API (for context lookups)
    domain_layer_url: str = "http://localhost:8002"

    # Agent Scheduler API (for ProcessGPT integration)
    agent_scheduler_url: str = "http://localhost:8089"

    # Scheduler
    poll_interval_seconds: int = 30
    max_concurrent_agents: int = 5
    agent_execution_timeout_seconds: int = 300

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
