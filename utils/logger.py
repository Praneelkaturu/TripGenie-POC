import logging
import re
from pathlib import Path

from config.settings import SERPAPI_KEY


LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)


def redact(text: str) -> str:
    text = str(text)

    text = re.sub(
        r"(?i)(api_key\s*=\s*)[^&\s]+",
        r"\1***",
        text,
    )

    if SERPAPI_KEY:
        text = text.replace(SERPAPI_KEY, "***")

    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record):
        message = super().format(record)
        return redact(message)


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.FileHandler(
            LOG_DIR / "tripgenie.log",
            encoding="utf-8",
        )
        handler.setFormatter(
            RedactingFormatter("%(asctime)s - %(levelname)s - %(message)s")
        )
        logger.addHandler(handler)

    return logger
