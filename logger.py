"""
logger.py — Централизованная система логирования для OS Manager.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
LOG_FILE = os.path.join(LOG_DIR, "os_manager.log")
LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

os.makedirs(LOG_DIR, exist_ok=True)

_loggers: dict = {}


def get_logger(module_name: str) -> logging.Logger:
    """
    Возвращает настроенный логгер для указанного модуля.

    :param module_name: Имя модуля (используется как имя логгера).
    :return: Экземпляр logging.Logger.
    """
    if module_name in _loggers:
        return _loggers[module_name]

    logger = logging.getLogger(module_name)
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=1 * 1024 * 1024,  # 1 MB
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))
        logger.addHandler(handler)

    _loggers[module_name] = logger
    return logger


LEVEL_MAP = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def show_logs(n: int = 50, level: str = None) -> None:
    """
    Читает файл лога и выводит последние n строк.

    :param n: Количество последних строк для отображения.
    :param level: Фильтр по уровню ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL').
    """
    if not os.path.exists(LOG_FILE):
        print("Лог-файл ещё не создан.")
        return

    with open(LOG_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()

    if level:
        level_upper = level.upper()
        filtered = []
        level_order = list(LEVEL_MAP.keys())
        target_idx = level_order.index(level_upper) if level_upper in level_order else 0
        for line in lines:
            for lvl in level_order[target_idx:]:
                if f"| {lvl} |" in line:
                    filtered.append(line)
                    break
        lines = filtered

    output = lines[-n:]
    if not output:
        print("Нет записей для отображения.")
        return
    print(f"\n{'='*60}")
    print(f"  Последние {len(output)} записей лога{f' (уровень >= {level})' if level else ''}")
    print(f"{'='*60}")
    for line in output:
        print(line, end="")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    log = get_logger("test")
    log.info("Тестовое INFO-сообщение")
    log.warning("Тестовое WARNING-сообщение")
    log.error("Тестовое ERROR-сообщение")
    show_logs(10)
