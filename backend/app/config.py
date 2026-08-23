"""
Application configuration using Pydantic Settings.
Reads from environment variables and .env file.
"""
import os
from pydantic_settings import BaseSettings

current_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.dirname(current_dir)
env_file_path = os.path.join(backend_dir, ".env")


class Settings(BaseSettings):
    # Anthropic Claude (primary LLM)
    ANTHROPIC_API_KEY: str = ""

    # OpenAI — optional, only needed if switching back to GPT
    OPENAI_API_KEY: str = ""

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""

    # App
    PORT: int = 8000
    HOST: str = "127.0.0.1"
    ENVIRONMENT: str = "development"

    # LLM provider: "anthropic" | "openai"
    LLM_PROVIDER: str = "anthropic"

    # Claude model
    CLAUDE_MODEL: str = "claude-3-haiku-20240307"

    # Dataset snapshot time (IST)
    SNAPSHOT_TIME: str = "2026-08-16T11:00:00+05:30"

    class Config:
        env_file = env_file_path
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()

