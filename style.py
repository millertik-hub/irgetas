"""Оформление сайта IRGETAS (автор: Даурен).

Бело-голубой стиль с объёмными (изометрическими) зданиями:
  * шапка: голубая карточка с названием и трёхмерным кварталом справа;
  * фон: белый с лёгкой голубизной и изометрической сеткой, внизу по краям бледные кварталы с краном;
  * карточки белые, кнопки голубые с иконками, заголовки шагов с кубиком.

Цвета те же, что в .streamlit/config.toml:
  основной #2F6FE0, тёмный #1E4FAE, светло-голубой #EAF2FF, фон полей #F1F6FE,
  рамки #DCE6F5, текст #13233F.

Здания рисуются кодом (функции _box, _house, _crane ниже), картинки в репозиторий класть не нужно.
В app.py:  apply_style()  один раз вверху, card("имя") для карточки, note("текст") для пометки.
"""
from html import escape
from urllib.parse import quote

import streamlit as st

# ---------------------------------------------------------------- изометрия

_C, _S = 0.866, 0.5  # cos 30°, sin 30°

HERO = {  # здания в шапке: белые на голубом
    "top": "#FFFFFF", "left": "#E4EEFF", "right": "#BCD2F8", "roof": "#F4F8FF",
    "win": "#8FB2EE", "edge": "#FFFFFF", "line": "#FFFFFF", "opacity": ".96",
}
SOFT = {  # здания на фоне страницы: бледно-голубые
    "top": "#F5F9FF", "left": "#DDE9FC", "right": "#C5D9F8", "roof": "#EEF4FF",
    "win": "#FFFFFF", "edge": "#B9CFF3", "line": "#AFC7EF", "opacity": ".75",
}


class _Iso:
    """Рисует изометрическую сцену в SVG: x вправо-вниз, y влево-вниз, z вверх.
    Размер картинки подбирается сам по нарисованному."""

    def __init__(self, unit, pal):
        self.u, self.pal, self.parts = unit, pal, []
        self.minx = self.miny = float("inf")
        self.maxx = self.maxy = float("-inf")

    def p(self, x, y, z):
        sx, sy = (x - y) * _C * self.u, (x + y) * _S * self.u - z * self.u
        self.minx, self.maxx = min(self.minx, sx), max(self.maxx, sx)
        self.miny, self.maxy = min(self.miny, sy), max(self.maxy, sy)
        return sx, sy

    def poly(self, pts, fill, edge=True, opacity=None):
        s = " ".join(f"{a:.1f},{b:.1f}" for a, b in (self.p(*q) for q in pts))
        stroke = f" stroke='{self.pal['edge']}' stroke-width='.8' stroke-linejoin='round'" if edge else ""
        op = f" fill-opacity='{opacity}'" if opacity else ""
        self.parts.append(f"<polygon points='{s}' fill='{fill}'{op}{stroke}/>")

    def line(self, a, b, width=1.2):
        (x1, y1), (x2, y2) = self.p(*a), self.p(*b)
        self.parts.append(f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' "
                          f"stroke='{self.pal['line']}' stroke-width='{width}' stroke-linecap='round'/>")

    def slab(self, x, y, w, d):
        """Плоская площадка под зданиями."""
        self.poly([(x, y, 0), (x + w, y, 0), (x + w, y + d, 0), (x, y + d, 0)], self.pal["top"], edge=False, opacity=".35")

    def tree(self, x, y, h=1.6, r=.75):
        sx, sy = self.p(x, y, 0)
        cx, cy = self.p(x, y, h)
        self.parts.append(f"<line x1='{sx:.1f}' y1='{sy:.1f}' x2='{cx:.1f}' y2='{cy:.1f}' "
                          f"stroke='{self.pal['line']}' stroke-width='1.4' stroke-linecap='round'/>")
        self.p(x - r, y - r, h + r)
        self.parts.append(f"<circle cx='{cx:.1f}' cy='{cy - r * self.u * .6:.1f}' r='{r * self.u:.1f}' "
                          f"fill='{self.pal['left']}' stroke='{self.pal['edge']}' stroke-width='.8'/>")

    def _windows(self, face, x, y, w, d, h, floor_h):
        win, floors = self.pal["win"], int(h / floor_h + 1e-9)
        length = w if face == "left" else d
        for k in range(floors):
            z0, z1 = k * floor_h + floor_h * .32, k * floor_h + floor_h * .78
            u = .35
            while u + .45 <= length - .25:
                if face == "left":
                    pts = [(x + u, y + d, z0), (x + u + .45, y + d, z0), (x + u + .45, y + d, z1), (x + u, y + d, z1)]
                else:
                    pts = [(x + w, y + u, z0), (x + w, y + u + .45, z0), (x + w, y + u + .45, z1), (x + w, y + u, z1)]
                self.poly(pts, win, edge=False)
                u += .85

    def box(self, x, y, w, d, h, windows=True, floor_h=1.0):
        pal = self.pal
        self.poly([(x, y + d, 0), (x + w, y + d, 0), (x + w, y + d, h), (x, y + d, h)], pal["left"])
        self.poly([(x + w, y, 0), (x + w, y + d, 0), (x + w, y + d, h), (x + w, y, h)], pal["right"])
        self.poly([(x, y, h), (x + w, y, h), (x + w, y + d, h), (x, y + d, h)], pal["top"])
        if windows:
            self._windows("left", x, y, w, d, h, floor_h)
            self._windows("right", x, y, w, d, h, floor_h)

    def house(self, x, y, w, d, h, rh):
        """Дом с двускатной крышей (конёк вдоль x)."""
        pal = self.pal
        self.box(x, y, w, d, h, windows=True, floor_h=h)
        m = y + d / 2
        self.poly([(x, y, h), (x + w, y, h), (x + w, m, h + rh), (x, m, h + rh)], pal["roof"])
        self.poly([(x + w, y, h), (x + w, y + d, h), (x + w, m, h + rh)], pal["right"])
        self.poly([(x, y + d, h), (x + w, y + d, h), (x + w, m, h + rh), (x, m, h + rh)], pal["top"])

    def crane(self, x, y, h, jib):
        """Башенный кран: решётчатая мачта и стрела вдоль -x."""
        a = .5
        for dx, dy in ((0, 0), (a, 0), (a, a), (0, a)):
            self.line((x + dx, y + dy, 0), (x + dx, y + dy, h), .9)
        z = 0
        while z < h - .1:
            self.line((x, y + a, z), (x + a, y + a, z + .8), .7)
            self.line((x + a, y, z), (x + a, y + a, z + .8), .7)
            z += .8
        c = y + a / 2
        self.line((x + a + 2.2, c, h), (x - jib, c, h), 1.3)
        self.line((x + a + 2.2, c, h + .45), (x - jib, c, h + .45), .9)
        self.line((x + a / 2, c, h + 2.2), (x - jib, c, h + .45), .8)
        self.line((x + a / 2, c, h + 2.2), (x + a + 2.2, c, h + .45), .8)
        self.line((x - jib * .6, c, h), (x - jib * .6, c, h - 4), .8)
        self.box(x + a + 1.4, y, .8, a, .7, windows=False)

    def svg(self, pad=4):
        x, y = self.minx - pad, self.miny - pad
        w, h = self.maxx - self.minx + 2 * pad, self.maxy - self.miny + 2 * pad
        return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='{x:.1f} {y:.1f} {w:.1f} {h:.1f}' "
                f"opacity='{self.pal['opacity']}'>{''.join(self.parts)}</svg>")


def _hero_city():
    s = _Iso(14, HERO)
    s.slab(-1, -1, 11, 12)
    s.box(0, 0, 3, 3, 9)
    s.box(5, -0.5, 3.2, 3, 6)
    s.house(0, 5, 3.4, 3, 2.4, 1.8)
    s.box(5.2, 4.2, 3, 3, 4)
    s.house(5.4, 8.6, 3, 2.6, 2, 1.5)
    return s.svg()


def _ground_city(side):
    """Квартал для низа страницы: side="left" (с краном) или "right"."""
    s = _Iso(12, {**SOFT, "opacity": ".85"})
    heights = [5, 9, 4, 11, 6] if side == "left" else [7, 4, 10, 5, 8]
    for i, h in zip(range(-2, 3), heights):
        s.box(i * 2.7, -i * 2.7, 2.4, 2.4, h)
        if side == "left" and i == -1:
            s.crane(i * 2.7 - 1.4, -i * 2.7 - 1.6, 13, 5)
    for i in range(-2, 3):
        x, y = i * 2.7 + 3.6, -i * 2.7 + 3.6
        if (i + (side == "right")) % 2:
            s.house(x, y, 2.4, 2.2, 1.8, 1.3)
        else:
            s.tree(x + 1.2, y + 1.1, 1.4, .6)
    return s.svg()


def _small_house():
    s = _Iso(9, {**SOFT, "opacity": "1", "edge": "#9DBBEB", "left": "#D3E3FB", "right": "#AFC8F2"})
    s.slab(-.6, -.6, 4.6, 4.2)
    s.house(0, 0, 3.4, 3, 2.2, 1.7)
    s.tree(4, 3.4, 1.4, .55)
    return s.svg(2)


def _cube():
    s = _Iso(9, {"top": "#8DB4F5", "left": "#2F6FE0", "right": "#1E4FAE",
                 "roof": "#8DB4F5", "win": "#fff", "edge": "#fff", "line": "#fff", "opacity": "1"})
    s.box(0, 0, 1.4, 1.4, 1.4, windows=False)
    return s.svg(1)


# иконки кнопок (рисуются цветом текста кнопки)
_ICON = ("xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' "
         "stroke-width='2' stroke-linecap='round' stroke-linejoin='round'")
ICON_HELMET = (f"<svg {_ICON}><path d='M2.5 17.5H21.5'/><path d='M4.5 17.5V15A7.5 7.5 0 0 1 19.5 15V17.5'/>"
               "<path d='M9.5 8.3V12.5M14.5 8.3V12.5'/></svg>")
ICON_CALC = (f"<svg {_ICON}><rect x='5' y='3' width='14' height='18' rx='2'/><path d='M8.5 7H15.5'/>"
             "<path d='M9 12h.01M12 12h.01M15 12h.01M9 15.5h.01M12 15.5h.01M15 15.5h.01M9 19h.01M12 19h6'/></svg>")
ICON_DOWNLOAD = f"<svg {_ICON}><path d='M12 4V15M7 10.5L12 15.5L17 10.5M5 20H19'/></svg>"
ICON_RESTART = f"<svg {_ICON}><path d='M20 12A8 8 0 1 1 17.66 6.34'/><path d='M20 4V9H15'/></svg>"


def _url(svg: str) -> str:
    return 'url("data:image/svg+xml,' + quote(" ".join(svg.split())) + '")'


# ---------------------------------------------------------------- CSS

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Onest:wght@400;500;600;700;800&display=swap');

:root {
    --irg-pri: #2F6FE0;        /* голубой: кнопки, акценты */
    --irg-pri-2: #4C8DF0;      /* светлее: градиенты */
    --irg-pri-dark: #1E4FAE;   /* заголовки, наведение */
    --irg-soft: #EAF2FF;       /* светло-голубая подложка */
    --irg-field: #F4F8FE;      /* фон полей ввода */
    --irg-card: #FFFFFF;
    --irg-ink: #13233F;
    --irg-muted: #5E6E89;
    --irg-bd: #DCE6F5;
    --irg-shadow: 0 1px 2px rgba(19, 35, 63, .04), 0 8px 24px rgba(30, 79, 174, .08);
    --irg-font: 'Onest', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
}

/* шрифт (иконки Streamlit не трогаем) */
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp th, .stApp td,
[data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"],
[data-testid="stMetricLabel"], [data-testid="stMetricValue"], .irg-note {
    font-family: var(--irg-font);
}
.stApp { color: var(--irg-ink); }

/* фон: белый с голубизной, изометрическая сетка, бледный квартал внизу */
.stApp {
    background-color: #F7FAFF;
    background-image:
        linear-gradient(180deg, rgba(247, 250, 255, 0) 0%, rgba(247, 250, 255, 0) 55%, rgba(247, 250, 255, .55) 100%),
        __GROUND_L__,
        __GROUND_R__,
        radial-gradient(1000px 460px at 85% -10%, rgba(76, 141, 240, .14), transparent 65%),
        radial-gradient(800px 380px at 0% 0%, rgba(47, 111, 224, .08), transparent 60%),
        repeating-linear-gradient(30deg, rgba(47, 111, 224, .045) 0 1px, transparent 1px 34px),
        repeating-linear-gradient(150deg, rgba(47, 111, 224, .045) 0 1px, transparent 1px 34px),
        linear-gradient(180deg, #FFFFFF 0%, #EEF4FD 100%);
    background-size: 100% 100%, 380px auto, 380px auto, auto, auto, auto, auto, auto;
    background-position: 0 0, left 1% bottom 0, right 1% bottom 0, 0 0, 0 0, 0 0, 0 0, 0 0;
    background-repeat: no-repeat;
}
/* на телефоне кварталы внизу не рисуем: там им не хватает места рядом с текстом */
@media (max-width: 640px) {
    .stApp { background-size: 100% 100%, 0 0, 0 0, auto, auto, auto, auto, auto; }
}
header[data-testid="stHeader"],
[data-testid="stAppViewContainer"], [data-testid="stMain"], .stMain { background: transparent; }

/* шапка: голубая карточка с названием и объёмным кварталом */
div[data-testid="stHeading"]:has(h1) {
    background:
        __HERO__ right 10px bottom 0 / auto 96% no-repeat,
        radial-gradient(420px 220px at 15% 0%, rgba(255, 255, 255, .22), transparent 70%),
        linear-gradient(135deg, #2F6FE0 0%, #3F80EC 55%, #69A4F4 100%);
    border-radius: 24px;
    padding: 34px 32px;
    min-height: 190px;
    display: flex;
    align-items: flex-end;
    box-shadow: 0 14px 34px rgba(47, 111, 224, .25);
    overflow: hidden;
}
.stApp h1 {
    color: var(--irg-ink);
    font-weight: 800;
    letter-spacing: -0.02em;
}
/* белый текст только внутри голубой шапки (в старых браузерах без :has() заголовок останется тёмным) */
div[data-testid="stHeading"]:has(h1) h1 {
    color: #FFFFFF;
    text-shadow: 0 2px 12px rgba(19, 35, 63, .18);
}
@media (max-width: 640px) {
    div[data-testid="stHeading"]:has(h1) {
        background-size: auto 62%, auto, auto;
        min-height: 210px;
        align-items: flex-start;
        padding: 24px 22px;
    }
}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--irg-muted); }

/* заголовки шагов: объёмный кубик слева */
div[data-testid="stHeading"] h3 {
    color: var(--irg-ink);
    font-weight: 700;
    letter-spacing: -0.01em;
    margin-top: 1.6rem;
}
div[data-testid="stHeading"] h3::before {
    content: "";
    display: inline-block;
    width: 22px;
    height: 26px;
    margin-right: 12px;
    vertical-align: -3px;
    background: __CUBE__ center / contain no-repeat;
}

/* форма шага 1 */
div[data-testid="stForm"] {
    background: var(--irg-card);
    border: 1px solid var(--irg-bd);
    border-radius: 20px;
    box-shadow: var(--irg-shadow);
    padding: 1.3rem 1.3rem 1rem;
}

/* поля ввода */
.stApp [data-baseweb="input"],
.stApp [data-baseweb="textarea"],
.stApp [data-baseweb="select"] > div {
    background: var(--irg-field) !important;
    border: 1px solid var(--irg-bd) !important;
    border-radius: 12px !important;
    transition: border-color .15s ease, box-shadow .15s ease;
}
.stApp [data-baseweb="input"] input, .stApp [data-baseweb="textarea"] textarea { background: transparent !important; }
.stApp [data-baseweb="input"]:focus-within,
.stApp [data-baseweb="textarea"]:focus-within,
.stApp [data-baseweb="select"] > div:focus-within {
    border-color: var(--irg-pri) !important;
    box-shadow: 0 0 0 3px rgba(47, 111, 224, .15);
}
.stApp span[data-baseweb="tag"] {
    background: var(--irg-soft) !important;
    border: 1px solid #CFE0FB !important;
    border-radius: 999px !important;
}
.stApp span[data-baseweb="tag"], .stApp span[data-baseweb="tag"] * { color: var(--irg-pri-dark) !important; }

/* карточки с итогом по технологиям */
div[data-testid="stMetric"] {
    background: var(--irg-card);
    border: 1px solid var(--irg-bd);
    border-radius: 18px;
    padding: 16px 16px 12px;
    box-shadow: var(--irg-shadow);
    position: relative;
    overflow: hidden;
}
div[data-testid="stMetric"]::before {
    content: "";
    position: absolute;
    left: 0; right: 0; top: 0;
    height: 4px;
    background: linear-gradient(90deg, var(--irg-pri), #8DB8F7);
}
div[data-testid="stMetricLabel"] p { color: var(--irg-muted); font-size: .85rem; }
div[data-testid="stMetricValue"] {
    color: var(--irg-pri-dark);
    font-weight: 800;
    font-size: 1.35rem;
    letter-spacing: -0.01em;
}
div[data-testid="stMetricValue"] > div,
div[data-testid="stMetricLabel"] > div,
div[data-testid="stMetricLabel"] p {
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
}

/* сообщения */
div[data-testid="stAlert"], div[data-testid="stAlert"] > div { border-radius: 14px; }
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) > div {
    background: var(--irg-soft);
    border: 1px solid #CFE0FB;
}
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) p { color: var(--irg-ink); }

/* таблица «Сравнение по этапам» */
div[data-testid="stDataFrame"] {
    background: var(--irg-card);
    border: 1px solid var(--irg-bd);
    border-radius: 16px;
    overflow: hidden;
    box-shadow: var(--irg-shadow);
}

/* таблицы позиций и предложений «под ключ» */
.stApp [data-testid="stMarkdownContainer"] table {
    border-collapse: separate;
    border-spacing: 0;
    border: 1px solid var(--irg-bd);
    border-radius: 14px;
    background: var(--irg-card);
}
.stApp [data-testid="stMarkdownContainer"] th {
    background: var(--irg-soft);
    color: var(--irg-pri-dark);
    font-weight: 700;
    border: none;
    border-bottom: 1px solid var(--irg-bd);
}
.stApp [data-testid="stMarkdownContainer"] td { border: none; border-bottom: 1px solid #EDF2FA; }
.stApp [data-testid="stMarkdownContainer"] tr:last-child td { border-bottom: none; }
.stApp [data-testid="stMarkdownContainer"] tbody tr:nth-child(even) td { background: #FAFCFF; }
/* ссылки синие и подчёркнутые (исправление 5) */
.stApp [data-testid="stMarkdownContainer"] a {
    color: #1D5FD1;
    text-decoration: underline;
    text-underline-offset: 2px;
}

/* раскрывающиеся блоки с позициями */
div[data-testid="stExpander"] {
    background: var(--irg-card);
    border: 1px solid var(--irg-bd);
    border-radius: 16px;
    overflow: hidden;
    box-shadow: var(--irg-shadow);
}
div[data-testid="stExpander"] details { border: none !important; }
div[data-testid="stExpander"] summary { font-weight: 600; transition: background .15s ease; }
div[data-testid="stExpander"] summary:hover { background: var(--irg-soft); color: var(--irg-pri-dark); }

/* кнопки */
.stApp button[data-testid="stBaseButton-secondary"],
.stApp button[data-testid="stBaseButton-primary"],
.stApp button[data-testid="stBaseButton-secondaryFormSubmit"],
.stApp button[data-testid="stBaseButton-primaryFormSubmit"] {
    background: linear-gradient(135deg, var(--irg-pri), var(--irg-pri-2));
    color: #fff;
    border: none;
    border-radius: 12px;
    font-weight: 700;
    padding: .6rem 1.3rem;
    box-shadow: 0 4px 14px rgba(47, 111, 224, .28);
    transition: box-shadow .15s ease, transform .15s ease, filter .15s ease;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}
.stApp button[data-testid^="stBaseButton-secondary"] p,
.stApp button[data-testid^="stBaseButton-primary"] p { color: #fff; font-weight: 700; }
.stApp button[data-testid^="stBaseButton-secondary"]:hover:not(:disabled),
.stApp button[data-testid^="stBaseButton-primary"]:hover:not(:disabled) {
    filter: brightness(1.06);
    box-shadow: 0 8px 22px rgba(47, 111, 224, .34);
    transform: translateY(-1px);
}
.stApp button[data-testid^="stBaseButton-secondary"]:disabled,
.stApp button[data-testid^="stBaseButton-primary"]:disabled {
    background: #C9D7EE;
    box-shadow: none;
    opacity: 1;
    cursor: not-allowed;
}

/* иконки на кнопках: каска, калькулятор, скачивание, обновить */
.stApp button[data-testid$="FormSubmit"]::before,
.stApp [data-testid="stButton"] button::before,
.stApp [data-testid="stDownloadButton"] button::before {
    content: "";
    display: inline-block;
    flex: none;
    width: 18px;
    height: 18px;
    margin-right: 8px;
    background-color: currentColor;
    -webkit-mask: var(--irg-icon) center / contain no-repeat;
    mask: var(--irg-icon) center / contain no-repeat;
}
.stApp button[data-testid$="FormSubmit"] { --irg-icon: __ICON_HELMET__; }
.stApp [data-testid="stButton"] button { --irg-icon: __ICON_CALC__; }
.stApp [data-testid="stDownloadButton"] button { --irg-icon: __ICON_DOWNLOAD__; }
.stApp [class*="st-key-pdf_card"] [data-testid="stButton"] button { --irg-icon: __ICON_RESTART__; }

/* «Начать заново»: белая кнопка с голубым контуром */
.stApp [class*="st-key-pdf_card"] [data-testid="stButton"] button {
    background: #FFFFFF;
    color: var(--irg-pri-dark);
    border: 1px solid #BFD3F5;
    box-shadow: none;
}
.stApp [class*="st-key-pdf_card"] [data-testid="stButton"] button p { color: var(--irg-pri-dark); }
.stApp [class*="st-key-pdf_card"] [data-testid="stButton"] button:hover:not(:disabled) {
    background: var(--irg-soft);
    box-shadow: none;
    filter: none;
}

/* карточка рекомендации ИИ */
[class*="st-key-rec_card"] {
    background: var(--irg-card);
    border-left: 5px solid var(--irg-pri);
    border-radius: 20px;
    box-shadow: var(--irg-shadow);
}
[class*="st-key-rec_card"] h1, [class*="st-key-rec_card"] h2,
[class*="st-key-rec_card"] h3, [class*="st-key-rec_card"] h4 {
    color: var(--irg-pri-dark);
    font-size: 1.05rem;
    font-weight: 700;
    margin-top: .8rem;
    text-shadow: none;
}

/* карточка «Готово»: светло-голубая, с объёмным домиком в углу */
[class*="st-key-pdf_card"] {
    background:
        __SMALL_HOUSE__ right 14px bottom 10px / 84px no-repeat,
        linear-gradient(135deg, #EAF2FF, #FFFFFF);
    border-radius: 20px;
}

/* пометка «оценка ориентировочная» */
.irg-note {
    background: #FFFFFF;
    border: 1px solid var(--irg-bd);
    border-left: 4px solid var(--irg-pri-2);
    border-radius: 12px;
    padding: 12px 14px;
    color: var(--irg-ink);
    margin-bottom: 12px;
}
</style>
"""

for _name, _svg in {
    "HERO": _hero_city(), "GROUND_L": _ground_city("left"), "GROUND_R": _ground_city("right"), "SMALL_HOUSE": _small_house(), "CUBE": _cube(),
    "ICON_HELMET": ICON_HELMET, "ICON_CALC": ICON_CALC,
    "ICON_DOWNLOAD": ICON_DOWNLOAD, "ICON_RESTART": ICON_RESTART,
}.items():
    CSS = CSS.replace(f"__{_name}__", _url(_svg))


def apply_style():
    """Подключает цвета и оформление. Вызывать один раз вверху app.py."""
    st.markdown(CSS, unsafe_allow_html=True)


def card(key):
    """Карточка-контейнер: with card("rec_card"): ..."""
    try:
        return st.container(border=True, key=key)
    except TypeError:  # старая версия Streamlit без параметра key
        return st.container(border=True)


def note(text):
    """Пометка с голубой полосой слева (текст берётся из texts.py)."""
    st.markdown(f'<div class="irg-note">{escape(text)}</div>', unsafe_allow_html=True)
