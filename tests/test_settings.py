import importlib

from config import settings


def test_data_mode_reads_environment(monkeypatch):
    monkeypatch.setenv("DATA_MODE", "live")
    importlib.reload(settings)

    assert settings.DATA_MODE == "live"

    monkeypatch.setenv("DATA_MODE", "mock")
    importlib.reload(settings)


def test_weights_add_up_to_one():
    assert sum(settings.WEIGHTS.values()) == 1.0
