from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = PROJECT_ROOT / "logs"

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def setup_logging() -> None:
    if getattr(setup_logging, "_configured", False):
        return

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    formatter = logging.Formatter(LOG_FORMAT)

    for name, filename in {
        "app": "app.log",
        "api": "api.log",
        "crawler": "crawler.log",
        "monitor": "monitor.log",
        "feishu": "feishu.log",
    }.items():
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.propagate = False

        handler = RotatingFileHandler(
            LOG_DIR / filename,
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(formatter)
        logger.handlers.clear()
        logger.addHandler(handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.handlers.clear()
    root_logger.addHandler(console_handler)

    setup_logging._configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
