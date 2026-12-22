from types import SimpleNamespace

import pytest
from langsmith import utils

from src.config import Settings
from src.services import tracing


@pytest.mark.parametrize("modern,legacy,expected", [
    (None, False, False), (None, True, True), (False, True, False), (True, False, True),
])
def test_tracing_precedence_and_context(monkeypatch, modern, legacy, expected):
    settings = Settings(_env_file=None, langsmith_tracing=modern, langchain_tracing_v2=legacy)
    monkeypatch.setattr(tracing, "get_settings", lambda: settings)
    # No request/export is performed; verify the SDK sees the resolved state.
    monkeypatch.setattr(tracing, "_client", lambda *args: SimpleNamespace())
    with tracing.runtime_tracing():
        assert bool(utils.tracing_is_enabled()) == expected
