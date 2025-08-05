import logging
from typing import Optional
from logging import Logger


def get_logger(logger_name: Optional[str] = None) -> Logger:
    return logging.getLogger(logger_name)
