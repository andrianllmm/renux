import pytest


@pytest.fixture(autouse=True)
def state_dir(tmp_path_factory, monkeypatch):
    """Keep tests away from the user's real undo history."""
    path = tmp_path_factory.mktemp("state")
    monkeypatch.setattr("renux.backup.user_state_dir", lambda *_, **__: str(path))
    return path
