import os
import pytest
import escalon.bakeoff.api as _bakeoff_api


@pytest.fixture(autouse=True)
def _reset_bakeoff_storage(monkeypatch, tmp_path):
    """Reset the storage singleton for each test so tests are isolated.

    Uses a per-test temp SQLite file so UNIQUE constraints never conflict
    across tests. Also ensures OPENROUTER_API_KEY is set so OpenRouterClient
    can be constructed (the actual API is never called because explore_repo
    and propose_tasks are patched with AsyncMock).
    """
    if not os.environ.get("OPENROUTER_API_KEY"):
        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-placeholder")

    # Force a fresh storage instance backed by a temp file for this test.
    _bakeoff_api._STORAGE = None
    db_path = tmp_path / "bakeoff_test.db"
    monkeypatch.setattr(_bakeoff_api, "_STORAGE", None)

    # Override get_storage to return a fresh in-tmp-path instance.
    from escalon.bakeoff.storage import BakeoffStorage

    def _fresh_storage() -> BakeoffStorage:
        global _current_storage
        if _bakeoff_api._STORAGE is None:
            s = BakeoffStorage(db_path)
            s.init_schema()
            _bakeoff_api._STORAGE = s
        return _bakeoff_api._STORAGE

    monkeypatch.setattr(_bakeoff_api, "get_storage", _fresh_storage)
    yield
    _bakeoff_api._STORAGE = None
