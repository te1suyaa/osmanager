"""
system_info.py — Отображение информации об операционной системе и железе.
"""

import platform
import socket
import time
import urllib.request

import psutil

from logger import get_logger
from utils import format_bytes, format_uptime, progress_bar, print_table

log = get_logger("system_info")


def _section(title: str) -> None:
    """Выводит заголовок секции."""
    print(f"\n{'─'*50}")
    print(f"  {title}")
    print(f"{'─'*50}")


def show_os_info() -> None:
    """Выводит информацию об операционной системе."""
    _section("🖥  Операционная система")
    try:
        uname = platform.uname()
        boot_time = psutil.boot_time()
        uptime = time.time() - boot_time
        boot_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(boot_time))

        print(f"  ОС:           {uname.system} {uname.release}")
        print(f"  Версия:       {uname.version[:60]}")
        print(f"  Архитектура:  {platform.architecture()[0]}")
        print(f"  Компьютер:    {socket.gethostname()}")
        try:
            user = psutil.users()[0].name if psutil.users() else platform.node()
        except Exception:
            user = "неизвестно"
        print(f"  Пользователь: {user}")
        print(f"  Последняя загрузка: {boot_str}")
        print(f"  Аптайм:       {format_uptime(uptime)}")
        log.info("Информация об ОС выведена успешно")
    except Exception as e:
        print(f"  Ошибка получения данных ОС: {e}")
        log.error(f"Ошибка show_os_info: {e}")


def show_cpu_info() -> None:
    """Выводит информацию о процессоре."""
    _section("⚙️  Процессор")
    try:
        freq = psutil.cpu_freq()
        print(f"  Модель:       {platform.processor() or 'Неизвестно'}")
        print(f"  Физ. ядра:    {psutil.cpu_count(logical=False)}")
        print(f"  Логич. потоки:{psutil.cpu_count(logical=True)}")
        if freq:
            print(f"  Частота:      {freq.current:.0f} МГц (макс. {freq.max:.0f} МГц)")
        total_cpu = psutil.cpu_percent(interval=1)
        print(f"  Общая загрузка: {progress_bar(total_cpu)}")
        per_cpu = psutil.cpu_percent(percpu=True)
        print(f"\n  Загрузка по ядрам:")
        for i, pct in enumerate(per_cpu):
            print(f"    Ядро {i:<2}: {progress_bar(pct, width=15)}")
        log.info("Информация о CPU выведена успешно")
    except Exception as e:
        print(f"  Ошибка получения данных CPU: {e}")
        log.error(f"Ошибка show_cpu_info: {e}")


def show_memory_info() -> None:
    """Выводит информацию об оперативной и swap-памяти."""
    _section("🧠  Память")
    try:
        ram = psutil.virtual_memory()
        swap = psutil.swap_memory()
        print(f"  RAM всего:    {format_bytes(ram.total)}")
        print(f"  RAM исп.:     {format_bytes(ram.used)}")
        print(f"  RAM своб.:    {format_bytes(ram.available)}")
        print(f"  RAM:          {progress_bar(ram.percent)}")
        print()
        print(f"  Swap всего:   {format_bytes(swap.total)}")
        print(f"  Swap исп.:    {format_bytes(swap.used)}")
        print(f"  Swap:         {progress_bar(swap.percent)}")
        log.info("Информация о памяти выведена успешно")
    except Exception as e:
        print(f"  Ошибка получения данных памяти: {e}")
        log.error(f"Ошибка show_memory_info: {e}")


def show_network_info() -> None:
    """Выводит информацию о сетевых интерфейсах и внешнем IP."""
    _section("🌐  Сеть")
    try:
        interfaces = psutil.net_if_addrs()
        rows = []
        for iface, addrs in interfaces.items():
            ipv4 = ipv6 = mac = "—"
            for addr in addrs:
                if addr.family == socket.AF_INET:
                    ipv4 = addr.address
                elif addr.family == socket.AF_INET6:
                    ipv6 = addr.address.split("%")[0]
                elif addr.family == psutil.AF_LINK:
                    mac = addr.address
            rows.append([iface, ipv4, ipv6[:20] if ipv6 != "—" else "—", mac])
        print_table(["Интерфейс", "IPv4", "IPv6", "MAC"], rows)

        print("  Внешний IP:   ", end="", flush=True)
        try:
            with urllib.request.urlopen("https://api.ipify.org", timeout=3) as resp:
                ext_ip = resp.read().decode()
            print(ext_ip)
        except Exception:
            print("Нет доступа к интернету")
        log.info("Информация о сети выведена успешно")
    except Exception as e:
        print(f"  Ошибка получения данных сети: {e}")
        log.error(f"Ошибка show_network_info: {e}")


def run() -> None:
    """Запускает подсистему информации о системе."""
    log.info("Запуск подсистемы информации о системе")
    show_os_info()
    show_cpu_info()
    show_memory_info()
    show_network_info()
    print()
    input("  Нажмите Enter для возврата в меню...")
