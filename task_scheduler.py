"""
task_scheduler.py — Планировщик задач: одноразовые, периодические, условные.
"""

import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import psutil

from logger import get_logger
from utils import confirm, print_table

log = get_logger("task_scheduler")

# ─── Структура задачи ────────────────────────────────────────────────────────

@dataclass
class Task:
    """Описание задачи планировщика."""
    name: str
    command: str
    task_type: str          # 'once' | 'repeat' | 'condition'
    param: float            # задержка / интервал / порог CPU%
    status: str = "ожидает"
    last_run: Optional[str] = None
    next_run: Optional[str] = None
    stdout: str = ""
    stderr: str = ""
    returncode: Optional[int] = None
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: Optional[threading.Thread] = field(default=None, repr=False)


# Глобальный реестр задач
_tasks: dict[str, Task] = {}
_tasks_lock = threading.Lock()


# ─── Выполнение ──────────────────────────────────────────────────────────────

def run_task(task: Task) -> None:
    """
    Выполняет команду задачи через subprocess, фиксирует stdout/stderr/код.

    :param task: Объект задачи для выполнения.
    """
    task.last_run = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    task.status = "выполняется"
    log.info(f"Запуск задачи '{task.name}': {task.command}")
    try:
        result = subprocess.run(
            task.command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        task.stdout = result.stdout
        task.stderr = result.stderr
        task.returncode = result.returncode
        if result.returncode != 0:
            task.status = "ошибка"
            log.error(f"Задача '{task.name}' завершилась с кодом {result.returncode}: {result.stderr[:200]}")
        else:
            task.status = "завершена" if task.task_type != "repeat" else "активна"
            log.info(f"Задача '{task.name}' выполнена успешно")
    except subprocess.TimeoutExpired:
        task.status = "таймаут"
        task.stderr = "Превышено время ожидания (60с)"
        log.error(f"Задача '{task.name}': таймаут")
    except Exception as e:
        task.status = "ошибка"
        task.stderr = str(e)
        log.error(f"Задача '{task.name}': {e}")


# ─── Логика типов задач ──────────────────────────────────────────────────────

def _run_once(task: Task) -> None:
    """Логика задачи типа 'once' — запуск через N секунд."""
    task.next_run = datetime.fromtimestamp(time.time() + task.param).strftime("%Y-%m-%d %H:%M:%S")
    task.stop_event.wait(task.param)
    if not task.stop_event.is_set():
        run_task(task)
    task.next_run = None


def _run_repeat(task: Task) -> None:
    """Логика задачи типа 'repeat' — запуск каждые N секунд."""
    task.status = "активна"
    while not task.stop_event.is_set():
        task.next_run = datetime.fromtimestamp(time.time() + task.param).strftime("%Y-%m-%d %H:%M:%S")
        task.stop_event.wait(task.param)
        if not task.stop_event.is_set():
            run_task(task)


def _run_condition(task: Task) -> None:
    """Логика задачи типа 'condition' — запуск при CPU < param%."""
    task.status = "ждёт условия"
    while not task.stop_event.is_set():
        task.stop_event.wait(10)
        if task.stop_event.is_set():
            break
        try:
            cpu = psutil.cpu_percent(interval=None)
            if cpu < task.param:
                log.info(f"Условие задачи '{task.name}' выполнено (CPU={cpu:.1f}%<{task.param}%)")
                run_task(task)
                task.status = "завершена"
                break
        except Exception as e:
            log.error(f"condition check '{task.name}': {e}")
    task.next_run = None


# ─── API ─────────────────────────────────────────────────────────────────────

def add_task(name: str, command: str, task_type: str, param: float) -> bool:
    """
    Добавляет и запускает задачу.

    :param name: Уникальное имя задачи.
    :param command: Команда для выполнения.
    :param task_type: Тип задачи ('once', 'repeat', 'condition').
    :param param: Задержка / интервал / порог CPU%.
    :return: True если задача добавлена успешно.
    """
    if not name.strip():
        print("  Ошибка: имя задачи не может быть пустым.")
        return False
    if not command.strip():
        print("  Ошибка: команда не может быть пустой.")
        return False
    if task_type not in ("once", "repeat", "condition"):
        print("  Ошибка: тип задачи должен быть 'once', 'repeat' или 'condition'.")
        return False

    with _tasks_lock:
        if name in _tasks:
            print(f"  Ошибка: задача с именем '{name}' уже существует.")
            return False

    if task_type == "repeat" and param < 5:
        if not confirm(f"  Интервал {param}с очень мал. Продолжить?"):
            print("  Отменено.")
            return False

    task = Task(name=name, command=command, task_type=task_type, param=param)

    runners = {"once": _run_once, "repeat": _run_repeat, "condition": _run_condition}
    thread = threading.Thread(target=runners[task_type], args=(task,),
                               name=f"task_{name}", daemon=True)
    task.thread = thread

    with _tasks_lock:
        _tasks[name] = task
    thread.start()
    print(f"  Задача '{name}' ({task_type}) добавлена и запущена.")
    log.info(f"Задача добавлена: '{name}' type={task_type} param={param}")
    return True


def list_tasks() -> None:
    """Выводит таблицу всех задач планировщика."""
    with _tasks_lock:
        tasks = list(_tasks.values())
    if not tasks:
        print("  Нет активных задач.")
        return
    rows = [[t.name, t.task_type, t.command[:30], t.status,
             t.next_run or "—"] for t in tasks]
    print_table(["Имя", "Тип", "Команда", "Статус", "Следующий запуск"], rows)
    log.info("Список задач выведен")


def delete_task(name: str) -> None:
    """
    Останавливает и удаляет задачу по имени.

    :param name: Имя задачи для удаления.
    """
    with _tasks_lock:
        task = _tasks.get(name)
    if not task:
        print(f"  Задача '{name}' не найдена.")
        return
    task.stop_event.set()
    if task.thread and task.thread.is_alive():
        task.thread.join(timeout=3)
    with _tasks_lock:
        _tasks.pop(name, None)
    print(f"  Задача '{name}' остановлена и удалена.")
    log.info(f"Задача удалена: '{name}'")


def show_task_output(name: str) -> None:
    """
    Выводит stdout и stderr последнего выполнения задачи.

    :param name: Имя задачи.
    """
    with _tasks_lock:
        task = _tasks.get(name)
    if not task:
        print(f"  Задача '{name}' не найдена.")
        return
    print(f"\n  Вывод задачи '{name}':")
    print(f"  Код возврата: {task.returncode}")
    print(f"  --- stdout ---")
    print(task.stdout or "  (нет вывода)")
    print(f"  --- stderr ---")
    print(task.stderr or "  (нет ошибок)")
    log.info(f"Вывод задачи '{name}' просмотрен")


def stop_all_tasks() -> None:
    """Останавливает все активные задачи планировщика."""
    with _tasks_lock:
        tasks = list(_tasks.values())
    for task in tasks:
        task.stop_event.set()
    for task in tasks:
        if task.thread and task.thread.is_alive():
            task.thread.join(timeout=2)
    log.info(f"Все задачи остановлены ({len(tasks)} шт.)")


# ─── Подменю ─────────────────────────────────────────────────────────────────

def run() -> None:
    """Запускает подсистему планировщика задач с подменю."""
    log.info("Запуск подсистемы планировщика задач")
    while True:
        print("\n  ┌─────────────────────────────────────┐")
        print("  │       Планировщик задач             │")
        print("  ├─────────────────────────────────────┤")
        print("  │  1. Список задач                    │")
        print("  │  2. Добавить задачу                 │")
        print("  │  3. Удалить задачу                  │")
        print("  │  4. Вывод задачи                    │")
        print("  │  0. Назад                           │")
        print("  └─────────────────────────────────────┘")
        choice = input("  Выбор: ").strip()

        if choice == "1":
            list_tasks()
        elif choice == "2":
            name = input("  Имя задачи: ").strip()
            command = input("  Команда: ").strip()
            print("  Тип: once / repeat / condition")
            ttype = input("  Тип: ").strip()
            param_str = input("  Параметр (сек/интервал/порог CPU%): ").strip()
            try:
                param = float(param_str)
                add_task(name, command, ttype, param)
            except ValueError:
                print("  Ошибка: параметр должен быть числом.")
        elif choice == "3":
            name = input("  Имя задачи: ").strip()
            if name:
                delete_task(name)
        elif choice == "4":
            name = input("  Имя задачи: ").strip()
            if name:
                show_task_output(name)
        elif choice == "0":
            break
        else:
            print("  Неверный выбор.")
