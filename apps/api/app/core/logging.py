"""极简日志配置：统一输出格式，便于审计与排错。"""
from __future__ import annotations

import logging
import sys

logger = logging.getLogger("steven")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(
        logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

__all__ = ["logger"]
