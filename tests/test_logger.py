import logging

from utils.logger import get_logger, redact


def test_api_key_is_redacted():
    message = "https://example.com/search?api_key=abc123"
    result = redact(message)

    assert "api_key=***" in result
    assert "abc123" not in result


def test_logger_does_not_write_raw_api_key(tmp_path, monkeypatch):
    import utils.logger as logger_module

    log_file = tmp_path / "tripgenie.log"

    class TestHandler(logging.FileHandler):
        pass

    logger = logging.getLogger("test_redaction_logger")
    logger.handlers.clear()
    logger.propagate = False
    logger.setLevel(logging.INFO)

    handler = TestHandler(log_file, encoding="utf-8")
    handler.setFormatter(
        logger_module.RedactingFormatter("%(message)s")
    )
    logger.addHandler(handler)

    logger.info("https://example.com/search?api_key=abc123")
    handler.close()

    content = log_file.read_text(encoding="utf-8")

    assert "api_key=***" in content
    assert "abc123" not in content


def test_serpapi_key_is_redacted(monkeypatch):
    import utils.logger as logger_module

    monkeypatch.setattr(logger_module, "SERPAPI_KEY", "secret123")

    result = logger_module.redact("Request key secret123")

    assert "secret123" not in result
    assert "***" in result
