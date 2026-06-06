"""
resource_monitor.py — Мониторинг ресурсов системы: CPU, RAM, диски, сеть.
"""

import csv
import os
import threading
import time
from datetime import datetime

import psutil

from logger import get_logger
from utils import format_bytes, print_table, progress_bar

log = get_logger("resource_monitor")

# Глобальный stop_event для использования из main.py
_monitor_stop_event = threading.Event()
_alert_stop_event = threading.Event()
_monitor_thread = None
_alert_thread = None


# ═══════════════════════════════════════════════════════════
#  ЧАСТЬ А — ЖИВОЙ МОНИТОРИНГ
# ═══════════════════════════════════════════════════════════

def _clear_terminal() -> None:
    """Очищает терминал кроссплатформенно."""
    os.system("cls" if os.name == "nt" else "clear")


def _print_monitor_snapshot() -> None:
    """Собирает и выводит текущую сводку метрик."""
    try:
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory()
        swap = psutil.swap_memory()
        net = psutil.net_io_counters()
        proc_count = len(psutil.pids())

        print("╔══════════════════════════════════════════════════╗")
        print("║           OS Manager — Мониторинг ресурсов       ║")
        print(f"║  {datetime.now().strftime('%Y-%m-%d %H:%M:%S'):<47}║")
        print("╠══════════════════════════════════════════════════╣")

        print(f"  CPU:   {progress_bar(cpu, 25)}  процессов: {proc_count}")
        print(f"  RAM:   {progress_bar(ram.percent, 25)}  {format_bytes(ram.used)}/{format_bytes(ram.total)}")
        print(f"  Swap:  {progress_bar(swap.percent, 25)}  {format_bytes(swap.used)}/{format_bytes(swap.total)}")

        print("\n  Диски:")
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
                print(f"    {part.device:<12} {progress_bar(usage.percent, 15)} "
                      f"{format_bytes(usage.used)}/{format_bytes(usage.total)}")
            except (PermissionError, OSError):
                continue

        print(f"\n  Сеть (с момента загрузки): "
              f"↑ {format_bytes(net.bytes_sent)}  ↓ {format_bytes(net.bytes_recv)}")

        # Топ-5 по CPU
        procs = []
        for p in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent']):
            try:
                procs.append(p.info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        top_cpu = sorted(procs, key=lambda x: x['cpu_percent'] or 0, reverse=True)[:5]
        top_ram = sorted(procs, key=lambda x: x['memory_percent'] or 0, reverse=True)[:5]

        print("\n  Топ-5 по CPU:")
        for p in top_cpu:
            print(f"    {p['pid']:<7} {(p['name'] or '')[:20]:<20} {p['cpu_percent']:.1f}%")

        print("\n  Топ-5 по RAM:")
        for p in top_ram:
            print(f"    {p['pid']:<7} {(p['name'] or '')[:20]:<20} {p['memory_percent']:.1f}%")

        print("\n  [Нажмите Enter для остановки]")
    except Exception as e:
        print(f"  Ошибка сбора метрик: {e}")


def start_monitor(interval: int = 2) -> None:
    """
    Запускает живой мониторинг ресурсов в фоновом потоке.

    :param interval: Интервал обновления в секундах.
    """
    stop_event = threading.Event()

    def monitor_loop():
        # Первый вызов для инициализации cpu_percent
        psutil.cpu_percent(interval=None)
        while not stop_event.is_set():
            _clear_terminal()
            _print_monitor_snapshot()
            stop_event.wait(interval)

    thread = threading.Thread(target=monitor_loop, name="monitor_live")
    thread.start()
    log.info(f"Живой мониторинг запущен, интервал={interval}с")

    try:
        input("")
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        thread.join()
        _clear_terminal()
        print("  Мониторинг остановлен.")
        log.info("Живой мониторинг остановлен")


# ═══════════════════════════════════════════════════════════
#  ЧАСТЬ Б — ЗАПИСЬ МЕТРИК В CSV
# ═══════════════════════════════════════════════════════════

def record_metrics(filename: str, interval: int = 2) -> None:
    """
    Записывает метрики ресурсов в CSV-файл, затем выводит статистику.

    :param filename: Путь к CSV-файлу для записи.
    :param interval: Интервал сбора в секундах.
    """
    stop_event = threading.Event()
    prev_net = psutil.net_io_counters()

    def record_loop():
        nonlocal prev_net
        with open(filename, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["datetime", "cpu", "ram", "swap", "net_sent_kb", "net_recv_kb"])
            psutil.cpu_percent(interval=None)
            while not stop_event.is_set():
                stop_event.wait(interval)
                try:
                    cpu = psutil.cpu_percent(interval=None)
                    ram = psutil.virtual_memory().percent
                    swap = psutil.swap_memory().percent
                    net = psutil.net_io_counters()
                    sent_kb = (net.bytes_sent - prev_net.bytes_sent) / 1024
                    recv_kb = (net.bytes_recv - prev_net.bytes_recv) / 1024
                    prev_net = net
                    row = [datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                           round(cpu, 1), round(ram, 1), round(swap, 1),
                           round(sent_kb, 2), round(recv_kb, 2)]
                    writer.writerow(row)
                    f.flush()
                except Exception as e:
                    log.error(f"record_loop: {e}")

    thread = threading.Thread(target=record_loop, name="monitor_csv")
    thread.start()
    print(f"  Запись метрик в '{filename}'. Нажмите Enter для остановки...")
    log.info(f"Запись метрик начата: {filename}")

    try:
        input("")
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        thread.join()

    # Анализ CSV
    _show_csv_stats(filename)


def _show_csv_stats(filename: str) -> None:
    """
    Читает CSV-файл метрик и выводит статистику (среднее, мин, макс).

    :param filename: Путь к CSV-файлу.
    """
    try:
        with open(filename, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        if not rows:
            print("  Данных для анализа нет.")
            return

        metrics = ["cpu", "ram", "swap", "net_sent_kb", "net_recv_kb"]
        print(f"\n  Статистика за {len(rows)} измерений:")
        stat_rows = []
        for m in metrics:
            vals = [float(r[m]) for r in rows if r.get(m)]
            if vals:
                stat_rows.append([m, f"{min(vals):.2f}", f"{max(vals):.2f}",
                                   f"{sum(vals)/len(vals):.2f}"])
        print_table(["Метрика", "Мин", "Макс", "Среднее"], stat_rows)
        log.info(f"Статистика CSV выведена: {filename}, {len(rows)} строк")
    except Exception as e:
        print(f"  Ошибка анализа CSV: {e}")
        log.error(f"_show_csv_stats: {e}")


# ═══════════════════════════════════════════════════════════
#  ЧАСТЬ В — ПОРОГОВЫЕ УВЕДОМЛЕНИЯ
# ═══════════════════════════════════════════════════════════

def set_alert(cpu_threshold: float = None, ram_threshold: float = None) -> threading.Event:
    """
    Запускает фоновый поток мониторинга пороговых значений.

    :param cpu_threshold: Порог CPU в % (None — не проверять).
    :param ram_threshold: Порог RAM в % (None — не проверять).
    :return: threading.Event для остановки потока.
    """
    stop_event = threading.Event()
    last_cpu_alert = 0.0
    last_ram_alert = 0.0

    def alert_loop():
        nonlocal last_cpu_alert, last_ram_alert
        while not stop_event.is_set():
            now = time.time()
            try:
                if cpu_threshold is not None:
                    cpu = psutil.cpu_percent(interval=1)
                    if cpu > cpu_threshold and (now - last_cpu_alert) >= 60:
                        msg = f"⚠  ВНИМАНИЕ: CPU={cpu:.1f}% > порог {cpu_threshold}%"
                        print(f"\n  {msg}")
                        log.warning(msg)
                        last_cpu_alert = now

                if ram_threshold is not None:
                    ram = psutil.virtual_memory().percent
                    if ram > ram_threshold and (now - last_ram_alert) >= 60:
                        msg = f"⚠  ВНИМАНИЕ: RAM={ram:.1f}% > порог {ram_threshold}%"
                        print(f"\n  {msg}")
                        log.warning(msg)
                        last_ram_alert = now
            except Exception as e:
                log.error(f"alert_loop: {e}")
            stop_event.wait(5)

    thread = threading.Thread(target=alert_loop, name="monitor_alert", daemon=True)
    thread.start()
    log.info(f"Пороговые уведомления запущены: CPU>{cpu_threshold}%, RAM>{ram_threshold}%")
    print(f"  Уведомления активны: CPU>{cpu_threshold}%  RAM>{ram_threshold}%")
    return stop_event


def stop_all_monitors() -> None:
    """Останавливает все активные фоновые потоки мониторинга."""
    _monitor_stop_event.set()
    _alert_stop_event.set()
    log.info("Все потоки мониторинга остановлены")


# ═══════════════════════════════════════════════════════════
#  ПОДМЕНЮ
# ═══════════════════════════════════════════════════════════

_active_alert_stop: threading.Event = None


def run() -> None:
    """Запускает подсистему мониторинга ресурсов с подменю."""
    global _active_alert_stop
    log.info("Запуск подсистемы мониторинга ресурсов")
    while True:
        print("\n  ┌─────────────────────────────────────┐")
        print("  │       Мониторинг ресурсов           │")
        print("  ├─────────────────────────────────────┤")
        print("  │  1. Живой мониторинг                │")
        print("  │  2. Запись метрик в CSV             │")
        print("  │  3. Настроить уведомления           │")
        print("  │  4. Остановить уведомления          │")
        print("  │  0. Назад                           │")
        print("  └─────────────────────────────────────┘")
        choice = input("  Выбор: ").strip()

        if choice == "1":
            iv = input("  Интервал в секундах [2]: ").strip()
            start_monitor(int(iv) if iv.isdigit() else 2)
        elif choice == "2":
            fname = input("  Имя CSV-файла [metrics.csv]: ").strip() or "metrics.csv"
            iv = input("  Интервал в секундах [2]: ").strip()
            record_metrics(fname, int(iv) if iv.isdigit() else 2)
        elif choice == "3":
            cpu_t = input("  Порог CPU % (Enter — отключить): ").strip()
            ram_t = input("  Порог RAM % (Enter — отключить): ").strip()
            cpu_val = float(cpu_t) if cpu_t else None
            ram_val = float(ram_t) if ram_t else None
            if _active_alert_stop:
                _active_alert_stop.set()
            _active_alert_stop = set_alert(cpu_val, ram_val)
        elif choice == "4":
            if _active_alert_stop:
                _active_alert_stop.set()
                _active_alert_stop = None
                print("  Уведомления остановлены.")
                log.info("Уведомления остановлены пользователем")
            else:
                print("  Нет активных уведомлений.")
        elif choice == "0":
            break
        else:
            print("  Неверный выбор.")
