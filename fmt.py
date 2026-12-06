"""Единое оформление сумм, дат и таблиц для сайта и PDF.

Если у Даурена уже есть свои функции вывода, достаточно подставить их сюда
под теми же именами: остальной код менять не придётся.
"""
from datetime import datetime

NB = "\u00a0"  # неразрывный пробел: сумма не переносится по частям
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]


def money(x) -> str:
    """2184000 -> '2 184 000 ₸'"""
    return f"{int(round(float(x))):,}".replace(",", NB) + f"{NB}₸"


def mln(x) -> str:
    """14000000 -> '14,0 млн ₸'"""
    return f"{float(x) / 1_000_000:.1f}".replace(".", ",") + f"{NB}млн{NB}₸"


def mln_range(lo, hi) -> str:
    """14,0–15,7 млн ₸ (одно число, если границы совпадают)"""
    a = f"{float(lo) / 1_000_000:.1f}".replace(".", ",")
    b = f"{float(hi) / 1_000_000:.1f}".replace(".", ",")
    return (f"{a}{NB}млн{NB}₸" if a == b else f"{a}–{b}{NB}млн{NB}₸")


def money_range(lo, hi) -> str:
    """2 746 182 – 2 924 155 ₸ (одна сумма, если границы совпадают)"""
    if round(float(lo)) == round(float(hi)):
        return money(lo)
    a = f"{int(round(float(lo))):,}".replace(",", NB)
    b = f"{int(round(float(hi))):,}".replace(",", NB)
    return f"{a}{NB}–{NB}{b}{NB}₸"


def num(x) -> str:
    """Количество: 31,54 или 1 200"""
    x = float(x)
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}".replace(",", NB)
    return f"{x:,.2f}".replace(",", NB).replace(".", ",")


def date_ru(value) -> str:
    """'2026-11-29' -> '29 ноября 2026 года'"""
    try:
        d = datetime.strptime(str(value).strip()[:10], "%Y-%m-%d")
        return f"{d.day} {MONTHS[d.month - 1]} {d.year} года"
    except ValueError:
        return str(value)


# ---------- таблицы со ссылками (Markdown: ссылки синие и кликабельные) ----------
def esc(text) -> str:
    """Экранирует символы, которые ломают Markdown-таблицу."""
    s = str(text).replace("|", "/").replace("\n", " ")
    for ch in ("*", "_", "$", "`", "~"):
        s = s.replace(ch, "\\" + ch)
    return s


def link(label: str, url: str) -> str:
    url = str(url).strip().replace(" ", "%20").replace(")", "%29")
    return f"[{esc(label)}]({url})" if url.startswith("http") else esc(label)


def md_table(headers, rows) -> str:
    head = "| " + " | ".join(headers) + " |\n| " + " | ".join("---" for _ in headers) + " |\n"
    return head + "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in rows)
