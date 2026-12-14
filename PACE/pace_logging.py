# pace_logging.py
import logging
import sys
import traceback
from pathlib import Path

LOGGER_NAME = "pace_ripcord"
LOG_FILE_NAME = "PACE.log"

_FILE_FORMAT = "%(asctime)s | %(levelname)-8s | %(module)-14s | %(message)s"


class _ConsoleHandler(logging.Handler):
    def emit(self, record):
        try:
            if sys.stdout is not None:
                sys.stdout.write(record.getMessage() + "\n")
            if record.exc_info and sys.stderr is not None:
                traceback.print_exception(*record.exc_info, file=sys.stderr)
        except Exception:
            self.handleError(record)


class _FileFormatter(logging.Formatter):
    def formatMessage(self, record):
        record.message = record.message.strip("\n")
        return super().formatMessage(record)


def _base_logger() -> logging.Logger:
    """Return the shared parent logger, adding the console handler once."""
    base = logging.getLogger(LOGGER_NAME)
    if not any(getattr(h, "_pace_console", False) for h in base.handlers):
        base.setLevel(logging.DEBUG)  # filtering stays with config.log_level, as before
        base.propagate = False        # don't duplicate into the root logger / third-party setups
        console = _ConsoleHandler()
        console.setLevel(logging.DEBUG)
        console._pace_console = True
        base.addHandler(console)
    return base


def get_logger(name: str) -> logging.Logger:
    """Logger for one module, e.g. get_logger(__name__) -> 'pace_ripcord.spider'."""
    _base_logger()
    return logging.getLogger(f"{LOGGER_NAME}.{name.rsplit('.', 1)[-1]}")


def start_inspection_log(inspection_path) -> Path:
    """Start writing PACE.log inside the inspection folder (replaces any previous run's file)."""
    stop_inspection_log()
    log_file = Path(inspection_path) / LOG_FILE_NAME
    handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(_FileFormatter(_FILE_FORMAT))
    handler._pace_inspection_file = True
    _base_logger().addHandler(handler)
    return log_file


def stop_inspection_log() -> None:
    """Close the inspection log file, if one is open."""
    base = _base_logger()
    for handler in list(base.handlers):
        if getattr(handler, "_pace_inspection_file", False):
            base.removeHandler(handler)
            handler.close()
