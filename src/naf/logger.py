"""Structured logging configuration for the Network Automation Framework."""

from __future__ import annotations

import logging
from pathlib import Path

from naf.config_loader import PROJECT_ROOT, load_yaml


def get_logger(name: str = "naf", config_path: str | Path | None = None) -> logging.Logger:
    """Return a configured logger using config/logging.yaml."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    cfg_file = Path(config_path) if config_path else PROJECT_ROOT / "config" / "logging.yaml"
    log_cfg = load_yaml(cfg_file).get("logging", {})

    level_name = str(log_cfg.get("level", "INFO")).upper()
    fmt = log_cfg.get("format", "%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    log_rel_path = log_cfg.get("file", "logs/framework.log")

    log_file = PROJECT_ROOT / log_rel_path
    log_file.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(fmt)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.setLevel(getattr(logging, level_name, logging.INFO))
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.propagate = False
    return logger
