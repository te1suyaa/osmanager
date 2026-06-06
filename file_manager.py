"""
file_manager.py — Файловый менеджер: навигация, операции с файлами, поиск и архивы.
"""

import hashlib
import os
import shutil
import stat
import time
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from logger import get_logger
from utils import confirm, format_bytes, print_table

log = get_logger("file_manager")

# Глобальное состояние текущей директории
current_dir: Path = Path.cwd()


# ═══════════════════════════════════════════════════════════
#  ЧАСТЬ А — НАВИГАЦИЯ И ПРОСМОТР
# ═══════════════════════════════════════════════════════════

def list_dir() -> None:
    """
    Выводит содержимое текущей директории таблицей:
    имя, тип, размер, дата изменения, права доступа.
    """
    global current_dir
    print(f"\n  Каталог: {current_dir}\n")
    rows = []
    try:
        entries = sorted(current_dir.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    except PermissionError:
        print("  Нет доступа к директории.")
        log.warning(f"list_dir: нет доступа к {current_dir}")
        return

    for entry in entries:
        try:
            st = entry.stat()
            ftype = "Файл" if entry.is_file() else "Папка"
            size = format_bytes(st.st_size) if entry.is_file() else "—"
            mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            mode = stat.filemode(st.st_mode)
            rows.append([entry.name, ftype, size, mtime, mode])
        except (PermissionError, OSError):
            rows.append([entry.name, "?", "?", "?", "?"])

    if not rows:
        print("  Директория пуста.")
    else:
        print_table(["Имя", "Тип", "Размер", "Изменён", "Права"], rows)
    log.info(f"list_dir: {current_dir}, элементов={len(rows)}")


def change_dir(path: str) -> None:
    """
    Переходит в указанную директорию.

    :param path: Путь (абсолютный, '..' или относительный).
    """
    global current_dir
    try:
        if path == "..":
            new_dir = current_dir.parent
        elif os.path.isabs(path):
            new_dir = Path(path)
        else:
            new_dir = current_dir / path

        new_dir = new_dir.resolve()
        if not new_dir.exists():
            print(f"  Путь не существует: {new_dir}")
            return
        if not new_dir.is_dir():
            print(f"  Это не директория: {new_dir}")
            return
        current_dir = new_dir
        print(f"  Текущий каталог: {current_dir}")
        log.info(f"change_dir → {current_dir}")
    except Exception as e:
        print(f"  Ошибка смены директории: {e}")
        log.error(f"change_dir: {e}")


def _tree_recursive(directory: Path, depth: int, max_depth: int, prefix: str = "") -> None:
    """
    Вспомогательная рекурсивная функция для отрисовки дерева.

    :param directory: Текущая директория.
    :param depth: Текущая глубина.
    :param max_depth: Максимальная глубина отображения.
    :param prefix: Строка-префикс для отступов.
    """
    if depth > max_depth:
        return
    try:
        entries = sorted(directory.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    except PermissionError:
        print(f"{prefix}  [нет доступа]")
        return

    for i, entry in enumerate(entries):
        is_last = i == len(entries) - 1
        connector = "└── " if is_last else "├── "
        icon = "📄 " if entry.is_file() else "📁 "
        print(f"{prefix}{connector}{icon}{entry.name}")
        if entry.is_dir():
            extension = "    " if is_last else "│   "
            _tree_recursive(entry, depth + 1, max_depth, prefix + extension)


def show_tree(depth: int = 2) -> None:
    """
    Рекурсивно выводит дерево директорий до указанной глубины.

    :param depth: Максимальная глубина отображения (по умолчанию 2).
    """
    print(f"\n  📁 {current_dir}")
    _tree_recursive(current_dir, 1, depth)
    log.info(f"show_tree: {current_dir}, глубина={depth}")


# ═══════════════════════════════════════════════════════════
#  ЧАСТЬ Б — ОПЕРАЦИИ С ФАЙЛАМИ
# ═══════════════════════════════════════════════════════════

def create_file(filename: str) -> None:
    """
    Создаёт пустой файл в текущей директории.

    :param filename: Имя нового файла.
    """
    path = current_dir / filename
    try:
        if path.exists():
            print(f"  Файл уже существует: {path}")
            return
        path.touch()
        print(f"  Создан файл: {path}")
        log.info(f"create_file: {path}")
    except Exception as e:
        print(f"  Ошибка создания файла: {e}")
        log.error(f"create_file: {e}")


def create_folder(folder_path: str) -> None:
    """
    Создаёт директорию (включая промежуточные).

    :param folder_path: Путь к новой директории.
    """
    path = current_dir / folder_path
    try:
        os.makedirs(path, exist_ok=True)
        print(f"  Создана папка: {path}")
        log.info(f"create_folder: {path}")
    except Exception as e:
        print(f"  Ошибка создания папки: {e}")
        log.error(f"create_folder: {e}")


def copy_item(src: str, dst: str) -> None:
    """
    Копирует файл или директорию. Запрашивает подтверждение при перезаписи.

    :param src: Исходный путь (относительный или абсолютный).
    :param dst: Путь назначения.
    """
    src_path = Path(src) if os.path.isabs(src) else current_dir / src
    dst_path = Path(dst) if os.path.isabs(dst) else current_dir / dst
    try:
        if dst_path.exists():
            if not confirm(f"  '{dst_path}' уже существует. Перезаписать?"):
                print("  Отменено.")
                return
        if src_path.is_dir():
            shutil.copytree(src_path, dst_path, dirs_exist_ok=True)
        else:
            shutil.copy2(src_path, dst_path)
        print(f"  Скопировано: {src_path} → {dst_path}")
        log.info(f"copy: {src_path} → {dst_path}")
    except Exception as e:
        print(f"  Ошибка копирования: {e}")
        log.error(f"copy: {e}")


def move_item(src: str, dst: str) -> None:
    """
    Перемещает или переименовывает файл/директорию.

    :param src: Исходный путь.
    :param dst: Путь назначения или новое имя.
    """
    src_path = Path(src) if os.path.isabs(src) else current_dir / src
    dst_path = Path(dst) if os.path.isabs(dst) else current_dir / dst
    try:
        shutil.move(str(src_path), str(dst_path))
        print(f"  Перемещено: {src_path} → {dst_path}")
        log.info(f"move: {src_path} → {dst_path}")
    except Exception as e:
        print(f"  Ошибка перемещения: {e}")
        log.error(f"move: {e}")


def delete_item(path_str: str) -> None:
    """
    Удаляет файл (без подтверждения) или директорию (с подтверждением если не пуста).

    :param path_str: Путь к файлу или директории.
    """
    path = Path(path_str) if os.path.isabs(path_str) else current_dir / path_str
    try:
        if not path.exists():
            print(f"  Не найдено: {path}")
            return
        if path.is_file():
            path.unlink()
            print(f"  Удалён файл: {path}")
            log.info(f"delete file: {path}")
        elif path.is_dir():
            if any(path.iterdir()):
                if not confirm(f"  Папка '{path.name}' не пуста. Удалить рекурсивно?"):
                    print("  Отменено.")
                    return
            shutil.rmtree(path)
            print(f"  Удалена папка: {path}")
            log.info(f"delete dir: {path}")
    except Exception as e:
        print(f"  Ошибка удаления: {e}")
        log.error(f"delete: {e}")


# ═══════════════════════════════════════════════════════════
#  ЧАСТЬ В — ПОИСК И АНАЛИЗ
# ═══════════════════════════════════════════════════════════

def search(pattern: str, search_dir: str = None) -> None:
    """
    Рекурсивно ищет файлы по шаблону (*.py, report_??.txt).

    :param pattern: Шаблон поиска (glob-синтаксис).
    :param search_dir: Директория поиска (по умолчанию — current_dir).
    """
    base = Path(search_dir) if search_dir else current_dir
    try:
        results = list(base.rglob(pattern))
        if not results:
            print(f"  Ничего не найдено по шаблону '{pattern}'.")
        else:
            rows = [[str(p), format_bytes(p.stat().st_size) if p.is_file() else "—"] for p in results]
            print_table(["Путь", "Размер"], rows)
            print(f"  Найдено: {len(results)} объектов")
        log.info(f"search '{pattern}' в {base}: {len(results)} результатов")
    except Exception as e:
        print(f"  Ошибка поиска: {e}")
        log.error(f"search: {e}")


def find_large_files(directory: str = None, min_mb: float = 10) -> None:
    """
    Находит файлы крупнее указанного размера.

    :param directory: Директория поиска.
    :param min_mb: Минимальный размер файла в МБ.
    """
    base = Path(directory) if directory else current_dir
    min_bytes = min_mb * 1024 * 1024
    try:
        results = [(p, p.stat().st_size) for p in base.rglob("*")
                   if p.is_file() and p.stat().st_size >= min_bytes]
        results.sort(key=lambda x: x[1], reverse=True)
        if not results:
            print(f"  Файлов крупнее {min_mb} МБ не найдено.")
        else:
            rows = [[str(p), format_bytes(size)] for p, size in results]
            print_table(["Файл", "Размер"], rows)
        log.info(f"find_large_files >{min_mb}MB в {base}: {len(results)} найдено")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"find_large_files: {e}")


def find_recent_files(directory: str = None, days: int = 7) -> None:
    """
    Находит файлы, изменённые за последние N дней.

    :param directory: Директория поиска.
    :param days: Количество дней.
    """
    base = Path(directory) if directory else current_dir
    cutoff = time.time() - days * 86400
    try:
        results = [(p, p.stat().st_mtime) for p in base.rglob("*")
                   if p.is_file() and p.stat().st_mtime >= cutoff]
        results.sort(key=lambda x: x[1], reverse=True)
        if not results:
            print(f"  Файлов за последние {days} дней не найдено.")
        else:
            rows = [[str(p), datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M")]
                    for p, mt in results]
            print_table(["Файл", "Изменён"], rows)
        log.info(f"find_recent_files {days}d в {base}: {len(results)} найдено")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"find_recent_files: {e}")


def dir_stats(directory: str = None) -> None:
    """
    Анализирует директорию: размер, количество файлов/папок, топ-10, расширения.

    :param directory: Директория для анализа (по умолчанию — current_dir).
    """
    base = Path(directory) if directory else current_dir
    total_size = 0
    file_count = 0
    dir_count = 0
    ext_stats: dict = defaultdict(lambda: {"count": 0, "size": 0})
    file_sizes = []

    try:
        for p in base.rglob("*"):
            try:
                if p.is_file():
                    size = p.stat().st_size
                    total_size += size
                    file_count += 1
                    ext = p.suffix.lower() or "(без расширения)"
                    ext_stats[ext]["count"] += 1
                    ext_stats[ext]["size"] += size
                    file_sizes.append((p, size))
                elif p.is_dir():
                    dir_count += 1
            except (PermissionError, OSError):
                continue

        print(f"\n  Статистика: {base}")
        print(f"  {'─'*45}")
        print(f"  Суммарный размер:  {format_bytes(total_size)}")
        print(f"  Файлов:            {file_count}")
        print(f"  Папок:             {dir_count}")

        top10 = sorted(file_sizes, key=lambda x: x[1], reverse=True)[:10]
        if top10:
            print(f"\n  Топ-10 самых больших файлов:")
            rows = [[p.name, format_bytes(s), str(p.parent)] for p, s in top10]
            print_table(["Файл", "Размер", "Путь"], rows)

        if ext_stats:
            print(f"\n  Разбивка по расширениям:")
            ext_rows = sorted(ext_stats.items(), key=lambda x: x[1]["size"], reverse=True)
            rows = [[ext, info["count"], format_bytes(info["size"])]
                    for ext, info in ext_rows[:15]]
            print_table(["Расширение", "Файлов", "Размер"], rows)

        log.info(f"dir_stats {base}: {file_count} файлов, {format_bytes(total_size)}")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"dir_stats: {e}")


def file_hash(filepath: str) -> None:
    """
    Вычисляет MD5 и SHA256 хэш указанного файла.

    :param filepath: Путь к файлу.
    """
    path = Path(filepath) if os.path.isabs(filepath) else current_dir / filepath
    try:
        md5 = hashlib.md5()
        sha256 = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                md5.update(chunk)
                sha256.update(chunk)
        print(f"\n  Хэши файла: {path.name}")
        print(f"  MD5:    {md5.hexdigest()}")
        print(f"  SHA256: {sha256.hexdigest()}")
        log.info(f"file_hash: {path} — MD5={md5.hexdigest()[:8]}...")
    except FileNotFoundError:
        print(f"  Файл не найден: {path}")
        log.warning(f"file_hash: файл не найден {path}")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"file_hash: {e}")


# ═══════════════════════════════════════════════════════════
#  ZIP-АРХИВЫ
# ═══════════════════════════════════════════════════════════

def create_zip(source: str, destination: str) -> None:
    """
    Запаковывает файл или директорию в ZIP-архив.

    :param source: Путь к файлу или директории для архивации.
    :param destination: Путь к создаваемому ZIP-архиву.
    """
    src = Path(source) if os.path.isabs(source) else current_dir / source
    dst = Path(destination) if os.path.isabs(destination) else current_dir / destination
    try:
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zf:
            if src.is_dir():
                for p in src.rglob("*"):
                    zf.write(p, p.relative_to(src.parent))
            else:
                zf.write(src, src.name)
        print(f"  Архив создан: {dst} ({format_bytes(dst.stat().st_size)})")
        log.info(f"create_zip: {src} → {dst}")
    except Exception as e:
        print(f"  Ошибка архивации: {e}")
        log.error(f"create_zip: {e}")


def extract_zip(archive: str, destination: str = None) -> None:
    """
    Распаковывает ZIP-архив.

    :param archive: Путь к архиву.
    :param destination: Директория для распаковки (по умолчанию — текущая).
    """
    arc = Path(archive) if os.path.isabs(archive) else current_dir / archive
    dst = Path(destination) if destination else current_dir
    try:
        with zipfile.ZipFile(arc, "r") as zf:
            zf.extractall(dst)
        print(f"  Распаковано: {arc} → {dst}")
        log.info(f"extract_zip: {arc} → {dst}")
    except zipfile.BadZipFile:
        print(f"  Не является ZIP-архивом: {arc}")
        log.error(f"extract_zip: BadZipFile {arc}")
    except Exception as e:
        print(f"  Ошибка распаковки: {e}")
        log.error(f"extract_zip: {e}")


def list_zip(archive: str) -> None:
    """
    Показывает содержимое ZIP-архива без распаковки.

    :param archive: Путь к ZIP-архиву.
    """
    arc = Path(archive) if os.path.isabs(archive) else current_dir / archive
    try:
        with zipfile.ZipFile(arc, "r") as zf:
            rows = []
            for info in zf.infolist():
                dt = datetime(*info.date_time).strftime("%Y-%m-%d %H:%M")
                rows.append([info.filename, format_bytes(info.file_size), dt])
        print(f"\n  Содержимое архива: {arc.name}")
        print_table(["Файл", "Размер", "Дата"], rows)
        log.info(f"list_zip: {arc}, файлов={len(rows)}")
    except zipfile.BadZipFile:
        print(f"  Не является ZIP-архивом: {arc}")
    except Exception as e:
        print(f"  Ошибка: {e}")
        log.error(f"list_zip: {e}")


# ═══════════════════════════════════════════════════════════
#  ПОДМЕНЮ
# ═══════════════════════════════════════════════════════════

def run() -> None:
    """Запускает подсистему файлового менеджера с подменю."""
    global current_dir
    log.info("Запуск подсистемы файлового менеджера")
    while True:
        print(f"\n  ┌─────────────────────────────────────┐")
        print(f"  │      Файловый менеджер              │")
        print(f"  │  Каталог: {str(current_dir)[:25]:<25}│")
        print(f"  ├─────────────────────────────────────┤")
        print(f"  │  1. Список файлов (ls)              │")
        print(f"  │  2. Сменить директорию (cd)         │")
        print(f"  │  3. Дерево директорий               │")
        print(f"  │  4. Создать файл                    │")
        print(f"  │  5. Создать папку                   │")
        print(f"  │  6. Копировать                      │")
        print(f"  │  7. Переместить/переименовать        │")
        print(f"  │  8. Удалить                         │")
        print(f"  │  9. Поиск по шаблону                │")
        print(f"  │ 10. Большие файлы                   │")
        print(f"  │ 11. Недавние файлы                  │")
        print(f"  │ 12. Статистика директории           │")
        print(f"  │ 13. Хэш файла                       │")
        print(f"  │ 14. Создать ZIP                     │")
        print(f"  │ 15. Распаковать ZIP                 │")
        print(f"  │ 16. Просмотр ZIP                    │")
        print(f"  │  0. Назад                           │")
        print(f"  └─────────────────────────────────────┘")
        choice = input("  Выбор: ").strip()

        if choice == "1":
            list_dir()
        elif choice == "2":
            path = input("  Путь (или '..'): ").strip()
            if path:
                change_dir(path)
        elif choice == "3":
            d = input("  Глубина [2]: ").strip()
            show_tree(int(d) if d.isdigit() else 2)
        elif choice == "4":
            name = input("  Имя файла: ").strip()
            if name:
                create_file(name)
        elif choice == "5":
            name = input("  Имя папки: ").strip()
            if name:
                create_folder(name)
        elif choice == "6":
            src = input("  Источник: ").strip()
            dst = input("  Назначение: ").strip()
            if src and dst:
                copy_item(src, dst)
        elif choice == "7":
            src = input("  Источник: ").strip()
            dst = input("  Назначение: ").strip()
            if src and dst:
                move_item(src, dst)
        elif choice == "8":
            name = input("  Путь для удаления: ").strip()
            if name:
                delete_item(name)
        elif choice == "9":
            pattern = input("  Шаблон (например *.py): ").strip()
            d = input("  Директория (Enter — текущая): ").strip() or None
            if pattern:
                search(pattern, d)
        elif choice == "10":
            mb = input("  Минимальный размер в МБ [10]: ").strip()
            find_large_files(min_mb=float(mb) if mb else 10)
        elif choice == "11":
            days = input("  Дней [7]: ").strip()
            find_recent_files(days=int(days) if days.isdigit() else 7)
        elif choice == "12":
            d = input("  Директория (Enter — текущая): ").strip() or None
            dir_stats(d)
        elif choice == "13":
            name = input("  Файл: ").strip()
            if name:
                file_hash(name)
        elif choice == "14":
            src = input("  Источник (файл или папка): ").strip()
            dst = input("  Имя архива (.zip): ").strip()
            if src and dst:
                create_zip(src, dst)
        elif choice == "15":
            arc = input("  Архив: ").strip()
            dst = input("  Куда распаковать (Enter — текущая): ").strip() or None
            if arc:
                extract_zip(arc, dst)
        elif choice == "16":
            arc = input("  Архив: ").strip()
            if arc:
                list_zip(arc)
        elif choice == "0":
            break
        else:
            print("  Неверный выбор.")
        input("\n  Нажмите Enter для продолжения...")
