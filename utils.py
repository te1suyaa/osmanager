"""
utils.py — Общие вспомогательные функции для OS Manager.
"""


def format_bytes(n: int) -> str:
    """
    Преобразует число байт в читаемую строку.

    :param n: Количество байт.
    :return: Строка вида '1.43 MB', '1023 B' и т.д.
    """
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.2f} {unit}" if unit != "B" else f"{int(n)} {unit}"
        n /= 1024
    return f"{n:.2f} PB"


def format_uptime(seconds: float) -> str:
    """
    Форматирует аптайм из секунд в строку вида 'Xd Xh Xm Xs'.

    :param seconds: Количество секунд аптайма.
    :return: Форматированная строка аптайма.
    """
    seconds = int(seconds)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    parts.append(f"{seconds}s")
    return " ".join(parts)


def progress_bar(percent: float, width: int = 20) -> str:
    """
    Создаёт текстовую прогресс-бару.

    :param percent: Процент заполнения (0–100).
    :param width: Ширина бара в символах.
    :return: Строка вида '[████░░░░░░] 45.0%'.
    """
    percent = max(0.0, min(100.0, float(percent)))
    filled = int(width * percent / 100)
    bar = "█" * filled + "░" * (width - filled)
    return f"[{bar}] {percent:.1f}%"


def print_table(headers: list, rows: list) -> None:
    """
    Выводит таблицу с выровненными столбцами.

    :param headers: Список заголовков столбцов.
    :param rows: Список строк (каждая строка — список значений).
    """
    all_rows = [headers] + [[str(v) for v in row] for row in rows]
    col_widths = [max(len(str(r[i])) for r in all_rows) for i in range(len(headers))]
    sep = "+" + "+".join("-" * (w + 2) for w in col_widths) + "+"

    def fmt_row(row):
        return "|" + "|".join(f" {str(row[i]):<{col_widths[i]}} " for i in range(len(row))) + "|"

    print(sep)
    print(fmt_row(headers))
    print(sep)
    for row in rows:
        print(fmt_row([str(v) for v in row]))
    print(sep)


def confirm(prompt: str) -> bool:
    """
    Запрашивает подтверждение у пользователя (y/n).

    :param prompt: Текст вопроса.
    :return: True если y, False если n.
    """
    while True:
        answer = input(f"{prompt} [y/n]: ").strip().lower()
        if answer == "y":
            return True
        elif answer == "n":
            return False
        else:
            print("Пожалуйста, введите 'y' или 'n'.")


if __name__ == "__main__":
    print(format_bytes(1023))
    print(format_bytes(1024))
    print(format_bytes(1_500_000))
    print(format_bytes(2_000_000_000))
    print(format_uptime(90061))
    print(progress_bar(45))
    print(progress_bar(100))
    print_table(["PID", "Имя", "CPU%"], [[1, "init", 0.1], [1234, "python", 5.3]])
