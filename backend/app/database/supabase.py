"""
Supabase client singleton.
Initialised once and reused throughout the application.
"""
from supabase import create_client, Client
from app.config import settings

_supabase_client: Client | None = None


def get_supabase_client() -> Client:
    """Return a Supabase client, creating it on first call."""
    global _supabase_client
    if _supabase_client is None:
        if not settings.SUPABASE_URL or not settings.SUPABASE_KEY:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_KEY must be set in the environment."
            )
        _supabase_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
    return _supabase_client
