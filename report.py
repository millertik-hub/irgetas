"""PDF-отчёт IRGETAS (ReportLab).

build_pdf(params, totals, table, explanation, price_date) -> bytes

  params       dict: area, floors, city, budget_tg, wishes, deadline
  totals, table  результат calc.calculate(...)
  explanation  текст рекомендации от ИИ
  price_date   дата цен из базы (строка)

Шрифт DejaVuSans.ttf нужен для русских букв. Он ищется в папке fonts/,
в корне проекта и в системных шрифтах.
"""
import io
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import texts
from calc import stage_comparison
from fmt import date_ru

BASE_DIR = Path(__file__).parent
FONT_DIRS = [BASE_DIR / "fonts", BASE_DIR, Path("/usr/share/fonts/truetype/dejavu")]

PRIMARY = colors.HexColor("#1F6F5C")
INK = colors.HexColor("#1B2A26")
MUTED = colors.HexColor("#6B7C76")
BORDER = colors.HexColor("#C9D8D2")
SECOND = colors.HexColor("#EEF4F1")

# Подписи таблиц PDF (остальные надписи берутся из texts.py)
L = {
    "area": "Общая площадь", "floors": "Этажность", "city": "Город", "budget": "Бюджет",
    "deadline": "Желаемый срок", "wishes": "Пожелания",
    "tech": "Технология", "range": "Смета «от — до»", "status": "Бюджет",
    "pack": "Дом «под ключ» у подрядчиков", "stage": "Этап",
    "sec_stages": "Смета по этапам", "total": "Итого",
    "partial": "Часть позиций оценена по частичным ставкам, поэтому реальная стоимость может быть выше. "
               "Количества для учебной ведомости (дом 100 м²) пересчитаны на ваши параметры по допущениям.",
    "footer": "IRGETAS · ориентировочная оценка", "page": "стр.",
}

_FONTS = {}

NB = "\u00a0"  # неразрывный пробел, как в fmt.py: сумма не разрывается по частям
KZ_TZ = timezone(timedelta(hours=5))  # время Казахстана: сервер Streamlit работает по UTC


def _find(name):
    for folder in FONT_DIRS:
        path = folder / name
        if path.exists():
            return path
    return None


def _setup_fonts():
    if _FONTS:
        return _FONTS
    regular = _find("DejaVuSans.ttf")
    if regular is None:
        raise RuntimeError("Не найден шрифт DejaVuSans.ttf (нужен для русских букв в PDF).")
    bold = _find("DejaVuSans-Bold.ttf") or regular
    pdfmetrics.registerFont(TTFont("DejaVu", str(regular)))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(bold)))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold",
                                  italic="DejaVu", boldItalic="DejaVu-Bold")
    has_tenge = 0x20B8 in pdfmetrics.getFont("DejaVu").face.charToGlyph
    _FONTS["cur"] = "₸" if has_tenge else "тг"
    return _FONTS


def _styles():
    base = ParagraphStyle("base", fontName="DejaVu", fontSize=9, leading=12.5, textColor=INK)
    return {
        "title": ParagraphStyle("title", parent=base, fontName="DejaVu-Bold", fontSize=17, leading=21,
                                textColor=PRIMARY, spaceAfter=2),
        "meta": ParagraphStyle("meta", parent=base, fontSize=8, textColor=MUTED, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base, fontName="DejaVu-Bold", fontSize=11.5, leading=15,
                             textColor=PRIMARY, spaceBefore=10, spaceAfter=4),
        "subh": ParagraphStyle("subh", parent=base, fontName="DejaVu-Bold", fontSize=9.5, leading=13,
                               spaceBefore=5, spaceAfter=2),
        "body": ParagraphStyle("body", parent=base, spaceAfter=2),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=12, bulletIndent=2,
                                 bulletFontName="DejaVu", spaceAfter=1),
        "small": ParagraphStyle("small", parent=base, fontSize=7.5, leading=10, textColor=MUTED, spaceBefore=4),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8, leading=10.5),
        "cellb": ParagraphStyle("cellb", parent=base, fontName="DejaVu-Bold", fontSize=8, leading=10.5),
        "cellc": ParagraphStyle("cellc", parent=base, fontSize=7.5, leading=9.5),
        "cellcb": ParagraphStyle("cellcb", parent=base, fontName="DejaVu-Bold", fontSize=7.5, leading=9.5),
    }


# ---------------------------------------------------------------- форматирование

def _n(x):
    """12345678 -> '12 345 678' (как на сайте)."""
    return f"{int(round(float(x))):,}".replace(",", NB)


def _rng(lo, hi, cur):
    """Как money_range на сайте: '14 700 000 – 16 400 000 ₸'; одна сумма, если границы совпадают.
    После тире обычный пробел: в узкой ячейке диапазон может перенестись на вторую строку."""
    if round(float(lo)) == round(float(hi)):
        return f"{_n(lo)}{NB}{cur}"
    return f"{_n(lo)}{NB}– {_n(hi)}{NB}{cur}"


def _inline(s):
    """Markdown -> разметка ReportLab (жирный текст), всё остальное экранируется."""
    s = escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"__(.+?)__", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\w*])", r"\1", s)
    return s.replace("`", "")


def _markdown(text, S):
    out = []
    for raw in str(text or "").replace("\r", "").split("\n"):
        s = raw.strip()
        if not s:
            out.append(Spacer(1, 3))
            continue
        if re.fullmatch(r"[-_=*|:\s]+", s):  # разделители и строка-разделитель таблицы
            continue
        m = re.match(r"^#{1,6}\s+(.*)$", s)
        if m:
            out.append(Paragraph(_inline(m.group(1)), S["subh"]))
            continue
        m = re.match(r"^[-*•]\s+(.*)$", s)
        if m:
            out.append(Paragraph(_inline(m.group(1)), S["bullet"], bulletText="•"))
            continue
        if s.startswith("|"):  # таблицу из ответа ИИ превращаем в строку
            s = " — ".join(c.strip() for c in s.strip("|").split("|") if c.strip())
        out.append(Paragraph(_inline(s), S["body"]))
    return out


def _table(data, widths, header=True, bold_last=False, pad=3):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), pad), ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), SECOND))
    if bold_last:
        style.append(("BACKGROUND", (0, -1), (-1, -1), SECOND))
    t.setStyle(TableStyle(style))
    return t


def _status(budget, row):
    if not budget:
        return "бюджет не указан"
    if budget < row["от, ₸"]:
        return "не укладывается в бюджет даже по учтённым позициям"
    pack_lo = row.get("пакет от, ₸")
    if pd.notna(pack_lo) and budget < pack_lo:
        return "учтённая часть в бюджете, но цена «под ключ» выше"
    return "укладывается в бюджет"


# ---------------------------------------------------------------- PDF

def build_pdf(params, totals, table, explanation, price_date):
    cur = _setup_fonts()["cur"]
    S = _styles()
    width = A4[0] - 30 * mm
    story = []

    story.append(Paragraph(escape(texts.PDF_TITLE), S["title"]))
    story.append(Paragraph(escape(texts.PDF_DATE.format(date=date_ru(datetime.now(KZ_TZ).strftime("%Y-%m-%d")))), S["meta"]))

    # --- параметры дома
    story.append(Paragraph(escape(texts.PDF_SEC_PARAMS), S["h2"]))
    budget = params.get("budget_tg")
    items = [
        (L["area"], f"{float(params['area']):g} м²"),
        (L["floors"], str(params["floors"])),
        (L["city"], params.get("city") or "—"),
        (L["budget"], f"{_n(budget)}{NB}{cur}" if budget else "—"),
        (L["deadline"], params.get("deadline") or "—"),
        (L["wishes"], params.get("wishes") or "—"),
    ]
    data = [[Paragraph(escape(k), S["cellb"]), Paragraph(escape(v), S["cell"])] for k, v in items]
    story.append(_table(data, [45 * mm, width - 45 * mm], header=False))

    # --- сравнение технологий
    story.append(Paragraph(escape(texts.PDF_SEC_COSTS), S["h2"]))
    head = [Paragraph(escape(L[k]), S["cellb"]) for k in ("tech", "range", "status", "pack")]
    data = [head]
    for _, t in totals.iterrows():
        info = (f"позиций: {int(t['позиций'])}; частично: {int(t['частично'])}; "
                f"без цены: {int(t['без цены'])}")
        pack_lo, pack_hi = t.get("пакет от, ₸"), t.get("пакет до, ₸")
        if pd.notna(pack_lo):
            if pd.notna(pack_hi) and round(pack_hi) != round(pack_lo):
                pack = _rng(pack_lo, pack_hi, cur)
            else:
                pack = f"{_n(pack_lo)}{NB}{cur}"
        else:
            pack = "—"
        data.append([
            Paragraph(f"<b>{escape(str(t['технология']))}</b><br/>"
                      f"<font size=\"7\" color=\"#6B7C76\">{escape(info)}</font>", S["cell"]),
            Paragraph(_rng(t["от, ₸"], t["до, ₸"], cur), S["cell"]),
            Paragraph(escape(_status(budget, t)), S["cell"]),
            Paragraph(pack, S["cell"]),
        ])
    story.append(_table(data, [32 * mm, 48 * mm, 58 * mm, width - 138 * mm]))

    # --- смета по этапам: та же таблица, что на сайте (порядок этапов, суммы и итог из calc.py)
    story.append(Paragraph(escape(L["sec_stages"]), S["h2"]))
    comp = stage_comparison(table)
    techs = [c for c in comp.columns if c != "Этап"]
    col = min(42 * mm, (width - 50 * mm) / max(len(techs), 1))

    def cell(text, style, bold=False):
        s = escape(str(text).replace("₸", cur)).replace(f"{NB}–{NB}", f"{NB}– ")
        return Paragraph(f"<b>{s}</b>" if bold else s, S[style])

    data = [[Paragraph(escape(L["stage"]), S["cellcb"])] +
            [Paragraph(escape(str(t)), S["cellcb"]) for t in techs]]
    last = len(comp) - 1
    for i, (_, r) in enumerate(comp.iterrows()):
        total_row = i == last
        data.append([cell(r["Этап"], "cellcb" if total_row else "cellc")] +
                    [cell(r[t], "cellc", bold=total_row) for t in techs])
    story.append(_table(data, [width - col * len(techs)] + [col] * len(techs), bold_last=True, pad=2))
    story.append(Paragraph(escape(L["partial"]), S["small"]))

    # --- рекомендация и план
    story.append(Paragraph(escape(texts.PDF_SEC_ADVICE), S["h2"]))
    story.extend(_markdown(explanation, S))

    # --- пометка
    story.append(Spacer(1, 8))
    date = date_ru(price_date) if price_date else texts.S5_NO_DATE
    story.append(Paragraph(escape(texts.PDF_NOTE.format(date=date)), S["small"]))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("DejaVu", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(15 * mm, 8 * mm, L["footer"])
        canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"{L['page']} {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm, title="IRGETAS", author="ZhB Team")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
