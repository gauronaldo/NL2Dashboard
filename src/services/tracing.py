"""Environment-controlled tracing shared by the runtime and evaluations."""
from functools import lru_cache

from langsmith import Client, tracing_context

from src.config import get_settings


@lru_cache
def _client(endpoint: str, key: str) -> Client:
    return Client(api_url=endpoint, api_key=key or None)


def runtime_tracing():
    settings = get_settings()
    return tracing_context(
        enabled=settings.tracing_enabled,
        project_name=settings.langchain_project,
        client=_client(settings.langchain_endpoint, settings.langchain_api_key) if settings.tracing_enabled else None,
    )
