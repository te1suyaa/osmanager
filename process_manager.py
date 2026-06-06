"""
process_manager.py — Управление и мониторинг процессов ОС.
"""

import os
import platform
import signal
import time

import psutil

from logger import get_logger
from utils import confirm, format_bytes, print_table

log = get_logger("process_manager")
SELF_PID = os.getpid()


# ─── Часть А: Список процессов ──────────────────────────────────────────────

def list_processes(sort_by: str = "cpu", filter_user: str = None,
                   min_cpu: float = None, min_ram: float = None) -> None:
    """
    Выводит список процессов с фильтрацией и сортировкой.

    :param sort_by: Поле для сортировки ('cpu', 'ram', 'pid', 'name').
    :param filter_user: Фильтр по имени пользователя.
    :param min_cpu: Минимальная загрузка CPU (%).
    :param min_ram: Минимальная RAM (МБ).
    """
    processes = []
    for proc in psutil.process_iter(['pid', 'name', 'status', 'cpu_percent',
                                      'memory_info', 'username', 'create_time']):
        try:
            info = proc.info
            ram_mb = info['memory_info'].rss / 1024 / 1024 if info['memory_info'] else 0
            cpu = info['cpu_percent'] or 0.0
            user = info['username'] or "—"
            started = time.strftime("%H:%M:%S", time.localtime(info['create_time']))

            if filter_user and filter_user.lower() not in user.lower():
                continue
            if min_cpu is not None and cpu < min_cpu:
                continue
            if min_ram is not None and ram_mb < min_ram:
                continue

            processes.append({
                "pid": info['pid'],
                "name": (info['name'] or "")[:20],
                "status": info['status'],
                "cpu": cpu,
                "ram_mb": round(ram_mb, 1),
                "user": user[:15],
                "started": started,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    key_map = {"cpu": "cpu", "ram": "ram_mb", "pid": "pid", "name": "name"}
    sort_key = key_map.get(sort_by, "cpu")
    processes.sort(key=lambda p: p[sort_key], reverse=(sort_key in ("cpu", "ram_mb")))

    rows = [[p["pid"], p["name"], p["status"], f"{p['cpu']:.1f}%",
             f"{p['ram_mb']} MB", p["user"], p["started"]] for p in processes]
    print_table(["PID", "Имя", "Статус", "CPU%", "RAM", "Пользователь", "Старт"], rows)
    log.info(f"Список процессов выведен (сортировка={sort_by}, найдено={len(processes)})")


# ─── Часть Б: Поиск и детали ─────────────────────────────────────────────────

def find_by_name(name: str) -> None:
    """
    Находит все процессы, содержащие указанную строку в имени.

    :param name: Подстрока для поиска в именах процессов.
    """
    results = []
    for proc in psutil.process_iter(['pid', 'name', 'status', 'cpu_percent',
                                      'memory_info', 'username']):
        try:
            if name.lower() in (proc.info['name'] or "").lower():
                ram_mb = proc.info['memory_info'].rss / 1024 / 1024 if proc.info['memory_info'] else 0
                results.append([proc.info['pid'], proc.info['name'],
                                 proc.info['status'], f"{proc.info['cpu_percent']:.1f}%",
                                 f"{ram_mb:.1f} MB", proc.info['username'] or "—"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if not results:
        print(f"  Процессы с именем '{name}' не найдены.")
        return
    print_table(["PID", "Имя", "Статус", "CPU%", "RAM", "Пользователь"], results)
    log.info(f"Поиск по имени '{name}': найдено {len(results)}")


def process_details(pid: int) -> None:
    """
    Выводит подробную информацию о процессе по PID.

    :param pid: Идентификатор процесса.
    """
    try:
        proc = psutil.Process(pid)
        with proc.oneshot():
            print(f"\n  Детали процесса PID={pid}")
            print(f"  {'─'*40}")
            print(f"  Имя:     {proc.name()}")
            print(f"  Статус:  {proc.status()}")
            print(f"  Исполняемый файл: {proc.exe()}")
            print(f"  Командная строка: {' '.join(proc.cmdline()[:5])}")

            try:
                files = proc.open_files()
                print(f"\n  Открытые файлы ({len(files)}):")
                for f in files[:10]:
                    print(f"    {f.path}")
            except psutil.AccessDenied:
                print("  Открытые файлы: нет доступа")

            try:
                conns = proc.connections()
                print(f"\n  Сетевые соединения ({len(conns)}):")
                for c in conns[:5]:
                    laddr = f"{c.laddr.ip}:{c.laddr.port}" if c.laddr else "—"
                    raddr = f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else "—"
                    print(f"    {c.type.name} {laddr} → {raddr} [{c.status}]")
            except psutil.AccessDenied:
                print("  Соединения: нет доступа")

            try:
                children = proc.children()
                print(f"\n  Дочерние процессы ({len(children)}):")
                for ch in children[:5]:
                    print(f"    PID={ch.pid} {ch.name()}")
            except psutil.AccessDenied:
                print("  Дочерние процессы: нет доступа")

        log.info(f"Просмотр деталей PID={pid}")
    except psutil.NoSuchProcess:
        print(f"  Процесс PID={pid} не найден.")
        log.warning(f"Детали: процесс PID={pid} не найден")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"Ошибка process_details PID={pid}: {e}")


# ─── Часть В: Управление процессами ──────────────────────────────────────────

def kill_process(pid: int, force: bool = False) -> None:
    """
    Завершает процесс (SIGTERM или SIGKILL).

    :param pid: Идентификатор процесса.
    :param force: Если True — SIGKILL, иначе SIGTERM.
    """
    if pid == SELF_PID:
        print("  Нельзя завершить собственный процесс программы.")
        return

    try:
        proc = psutil.Process(pid)
        name = proc.name()
        user = proc.username()
        system_users = {"root", "SYSTEM", "NT AUTHORITY\\SYSTEM"}

        if pid < 100 or user in system_users:
            if not confirm(f"  PID={pid} ({name}) — системный процесс. Завершить?"):
                print("  Отменено.")
                return

        if force:
            proc.kill()
            action = "SIGKILL"
        else:
            proc.terminate()
            action = "SIGTERM"

        print(f"  Сигнал {action} отправлен процессу PID={pid} ({name})")
        log.info(f"Процесс PID={pid} ({name}) завершён ({action})")
    except psutil.NoSuchProcess:
        print(f"  Процесс PID={pid} не найден.")
        log.warning(f"kill: PID={pid} не найден")
    except psutil.AccessDenied:
        print(f"  Нет прав для завершения PID={pid}.")
        log.error(f"kill: нет прав к PID={pid}")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"kill PID={pid}: {e}")


def suspend_process(pid: int) -> None:
    """
    Приостанавливает процесс (SIGSTOP на Linux, suspend() на Windows).

    :param pid: Идентификатор процесса.
    """
    try:
        proc = psutil.Process(pid)
        if platform.system() == "Windows":
            proc.suspend()
        else:
            os.kill(pid, signal.SIGSTOP)
        print(f"  Процесс PID={pid} приостановлен.")
        log.info(f"Процесс PID={pid} приостановлен")
    except psutil.NoSuchProcess:
        print(f"  Процесс PID={pid} не найден.")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"suspend PID={pid}: {e}")


def resume_process(pid: int) -> None:
    """
    Возобновляет приостановленный процесс (SIGCONT на Linux, resume() на Windows).

    :param pid: Идентификатор процесса.
    """
    try:
        proc = psutil.Process(pid)
        if platform.system() == "Windows":
            proc.resume()
        else:
            os.kill(pid, signal.SIGCONT)
        print(f"  Процесс PID={pid} возобновлён.")
        log.info(f"Процесс PID={pid} возобновлён")
    except psutil.NoSuchProcess:
        print(f"  Процесс PID={pid} не найден.")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"resume PID={pid}: {e}")


def set_priority(pid: int, level: int) -> None:
    """
    Устанавливает nice-значение (приоритет) процессу.

    :param pid: Идентификатор процесса.
    :param level: Значение nice (-20..19 на Linux, или константы psutil на Windows).
    """
    try:
        proc = psutil.Process(pid)
        proc.nice(level)
        print(f"  Приоритет PID={pid} установлен: {level}")
        log.info(f"Приоритет PID={pid} = {level}")
    except psutil.NoSuchProcess:
        print(f"  Процесс PID={pid} не найден.")
    except psutil.AccessDenied:
        print(f"  Нет прав для изменения приоритета PID={pid}.")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"set_priority PID={pid}: {e}")


# ─── Подменю ──────────────────────────────────────────────────────────────────

def run() -> None:
    """Запускает подсистему менеджера процессов с подменю."""
    log.info("Запуск подсистемы менеджера процессов")
    while True:
        print("\n  ┌─────────────────────────────────┐")
        print("  │     Менеджер процессов          │")
        print("  ├─────────────────────────────────┤")
        print("  │ 1. Список процессов             │")
        print("  │ 2. Поиск по имени               │")
        print("  │ 3. Детали процесса              │")
        print("  │ 4. Завершить процесс            │")
        print("  │ 5. Приостановить процесс        │")
        print("  │ 6. Возобновить процесс          │")
        print("  │ 7. Изменить приоритет           │")
        print("  │ 0. Назад                        │")
        print("  └─────────────────────────────────┘")
        choice = input("  Выбор: ").strip()

        if choice == "1":
            sort = input("  Сортировка (cpu/ram/pid/name) [cpu]: ").strip() or "cpu"
            fu = input("  Фильтр по пользователю (Enter — пропустить): ").strip() or None
            list_processes(sort_by=sort, filter_user=fu)
        elif choice == "2":
            name = input("  Имя процесса: ").strip()
            if name:
                find_by_name(name)
        elif choice == "3":
            pid_str = input("  PID: ").strip()
            if pid_str.isdigit():
                process_details(int(pid_str))
        elif choice == "4":
            pid_str = input("  PID: ").strip()
            force = input("  Принудительно? (y/n) [n]: ").strip().lower() == "y"
            if pid_str.isdigit():
                kill_process(int(pid_str), force=force)
        elif choice == "5":
            pid_str = input("  PID: ").strip()
            if pid_str.isdigit():
                suspend_process(int(pid_str))
        elif choice == "6":
            pid_str = input("  PID: ").strip()
            if pid_str.isdigit():
                resume_process(int(pid_str))
        elif choice == "7":
            pid_str = input("  PID: ").strip()
            lvl_str = input("  Приоритет (-20..19): ").strip()
            if pid_str.isdigit() and lvl_str.lstrip("-").isdigit():
                set_priority(int(pid_str), int(lvl_str))
        elif choice == "0":
            break
        else:
            print("  Неверный выбор.")
