"""
main.py — Главное меню OS Manager.
Объединяет все подсистемы с корректной обработкой сигналов и логированием.
"""

import os
import platform
import sys

# Добавляем директорию проекта в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import psutil

from logger import get_logger, show_logs
import system_info
import process_manager
import file_manager
import resource_monitor
import task_scheduler

log = get_logger("main")

VERSION = "1.0"


def _get_username() -> str:
    """Возвращает имя текущего пользователя."""
    try:
        users = psutil.users()
        if users:
            return users[0].name
    except Exception:
        pass
    try:
        return os.environ.get("USER") or os.environ.get("USERNAME") or "unknown"
    except Exception:
        return "unknown"


def _get_os_name() -> str:
    """Возвращает красивое имя ОС."""
    system = platform.system()
    if system == "Windows":
        return platform.win32_ver()[0] or "Windows"
    elif system == "Darwin":
        return f"macOS {platform.mac_ver()[0]}"
    elif system == "Linux":
        try:
            with open("/etc/os-release") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        return line.split("=", 1)[1].strip().strip('"')
        except Exception:
            pass
        return f"Linux {platform.release()}"
    return system


def print_header() -> None:
    """Выводит шапку главного меню."""
    username = _get_username()
    os_name = _get_os_name()
    width = 44

    # Обрезаем длинные строки
    user_str = f"Пользователь: {username}"[:width - 4]
    os_str = f"ОС: {os_name}"[:width - 4]

    print()
    print("╔" + "═" * width + "╗")
    print(f"║  {'OS Manager v' + VERSION:<{width - 2}}║")
    print(f"║  {user_str:<{width - 2}}║")
    print(f"║  {os_str:<{width - 2}}║")
    print("╚" + "═" * width + "╝")


def print_menu() -> None:
    """Выводит пункты главного меню."""
    print()
    print("  1. Информация о системе")
    print("  2. Менеджер процессов")
    print("  3. Файловый менеджер")
    print("  4. Мониторинг ресурсов")
    print("  5. Планировщик задач")
    print("  6. Просмотр логов")
    print("  0. Выход")
    print()


def logs_menu() -> None:
    """Подменю просмотра логов."""
    while True:
        print("\n  ┌─────────────────────────────────────┐")
        print("  │         Просмотр логов              │")
        print("  ├─────────────────────────────────────┤")
        print("  │  1. Последние 50 строк              │")
        print("  │  2. Только WARNING и выше           │")
        print("  │  3. Только ERROR и выше             │")
        print("  │  4. Указать количество строк        │")
        print("  │  0. Назад                           │")
        print("  └─────────────────────────────────────┘")
        choice = input("  Выбор: ").strip()
        if choice == "1":
            show_logs(50)
        elif choice == "2":
            show_logs(50, level="WARNING")
        elif choice == "3":
            show_logs(50, level="ERROR")
        elif choice == "4":
            n = input("  Количество строк: ").strip()
            lvl = input("  Уровень (INFO/WARNING/ERROR, Enter — все): ").strip() or None
            show_logs(int(n) if n.isdigit() else 50, level=lvl)
        elif choice == "0":
            break
        else:
            print("  Неверный выбор.")


def shutdown() -> None:
    """Корректное завершение: остановка всех фоновых потоков."""
    print("\n  Завершение работы...")
    try:
        task_scheduler.stop_all_tasks()
        resource_monitor.stop_all_monitors()
    except Exception as e:
        log.error(f"Ошибка при завершении: {e}")
    log.info("OS Manager завершён")
    print("  До свидания!")


def main() -> None:
    """Главный цикл программы."""
    log.info(f"OS Manager v{VERSION} запущен")

    MENU_MAP = {
        "1": system_info.run,
        "2": process_manager.run,
        "3": file_manager.run,
        "4": resource_monitor.run,
        "5": task_scheduler.run,
        "6": logs_menu,
    }

    try:
        while True:
            print_header()
            print_menu()
            choice = input("  Выбор: ").strip()

            if choice == "0":
                break
            elif choice in MENU_MAP:
                log.info(f"Переход в подсистему: пункт {choice}")
                try:
                    MENU_MAP[choice]()
                except Exception as e:
                    print(f"\n  Ошибка в подсистеме: {e}")
                    log.error(f"Ошибка в подсистеме {choice}: {e}")
            else:
                print("  Неверный выбор. Введите цифру от 0 до 6.")

    except KeyboardInterrupt:
        print()
        log.info("OS Manager прерван пользователем (Ctrl+C)")
    finally:
        shutdown()


if __name__ == "__main__":
    main()
