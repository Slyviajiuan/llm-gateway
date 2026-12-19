"""结构化 JSON 日志。"""
from __future__ import annotations

import logging
import sys

import orjson

from .traces import request_id_var

_logger = logging.getLogger("gateway")
_logger.setLevel(logging.INFO)
_handler = logging.StreamHandler(sys.stdout)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get("-"),
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        extra = getattr(record, "extra_fields", None)
        if extra:
            payload.update(extra)
        return orjson.dumps(payload).decode("utf-8")


_handler.setFormatter(JsonFormatter())
if not _logger.handlers:
    _logger.addHandler(_handler)


def get_logger() -> logging.Logger:
    return _logger


def log_event(event: str, **fields) -> None:
    _logger.info(event, extra={"extra_fields": fields})
