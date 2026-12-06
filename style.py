"""Оформление сайта IRGETAS (автор: Даурен).

Тёмный «голографический» стиль, как интерфейс на экране диспетчерской стройки:
  * фон на весь экран: тёмно-синий, сетка, перспективный «пол», каркасные небоскрёбы
    по бокам, объёмные кварталы внизу, радар и строки кода по углам;
  * центральная часть растянута почти на весь экран, панели полупрозрачные, сквозь них виден фон;
  * шапка и форма: тёмные панели с неоновой голубой рамкой и уголками;
  * поля ввода с голубой (левая колонка) и оранжевой (правая колонка) подсветкой;
  * главная кнопка оранжевая с уголками и штриховкой, на кнопках иконки.

Цвета те же, что в .streamlit/config.toml (тёмная тема):
  фон #07111F, панели #0C1D31, голубой неон #22D3EE, синий #3B82F6,
  оранжевый #F97316, текст #E3F2FF.

Все рисунки строятся кодом ниже, картинки в репозиторий класть не нужно.
В app.py:  apply_style()  один раз вверху, card("имя") для карточки, note("текст") для пометки.
"""
from html import escape
from urllib.parse import quote

import streamlit as st

CYAN, BLUE, ORANGE = "#22D3EE", "#3B82F6", "#F97316"

_GLOW = ("<defs><filter id='g' x='-20%' y='-20%' width='140%' height='140%'>"
         "<feGaussianBlur stdDeviation='{b}' result='b'/>"
         "<feMerge><feMergeNode in='b'/><feMergeNode in='SourceGraphic'/></feMerge></filter></defs>")


# ---------------------------------------------------------------- изометрия (объёмные здания)

_C, _S = 0.866, 0.5  # cos 30°, sin 30°

HOLO = {  # голограмма в шапке: полупрозрачные голубые грани, яркие рёбра
    "top": "rgba(34,211,238,.30)", "left": "rgba(34,211,238,.14)", "right": "rgba(59,130,246,.22)",
    "roof": "rgba(34,211,238,.22)", "win": "rgba(165,243,252,.75)", "edge": "#67E8F9",
    "line": "#67E8F9", "glow": 1.6, "opacity": "1",
}
DARK = {  # тёмные кварталы внизу экрана: тёмные грани, светящиеся окна
    "top": "#12304F", "left": "#0B1F36", "right": "#081829", "roof": "#123A5E",
    "win": "rgba(56,189,248,.55)", "edge": "rgba(34,211,238,.45)", "line": "rgba(34,211,238,.6)",
    "glow": 0, "opacity": ".9",
}


class _Iso:
    """Изометрическая сцена в SVG: x вправо-вниз, y влево-вниз, z вверх. Размер подбирается сам."""

    def __init__(self, unit, pal):
        self.u, self.pal, self.parts = unit, pal, []
        self.minx = self.miny = float("inf")
        self.maxx = self.maxy = float("-inf")

    def p(self, x, y, z):
        sx, sy = (x - y) * _C * self.u, (x + y) * _S * self.u - z * self.u
        self.minx, self.maxx = min(self.minx, sx), max(self.maxx, sx)
        self.miny, self.maxy = min(self.miny, sy), max(self.maxy, sy)
        return sx, sy

    def poly(self, pts, fill, edge=True):
        s = " ".join(f"{a:.1f},{b:.1f}" for a, b in (self.p(*q) for q in pts))
        stroke = f" stroke='{self.pal['edge']}' stroke-width='1' stroke-linejoin='round'" if edge else ""
        self.parts.append(f"<polygon points='{s}' fill='{fill}'{stroke}/>")

    def line(self, a, b, width=1.0):
        (x1, y1), (x2, y2) = self.p(*a), self.p(*b)
        self.parts.append(f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' "
                          f"stroke='{self.pal['line']}' stroke-width='{width}' stroke-linecap='round'/>")

    def slab(self, x, y, w, d, step=1.0):
        """Площадка с сеткой под зданиями."""
        self.poly([(x, y, 0), (x + w, y, 0), (x + w, y + d, 0), (x, y + d, 0)], "rgba(34,211,238,.08)")
        k = step
        while k < w:
            self.line((x + k, y, 0), (x + k, y + d, 0), .4)
            k += step
        k = step
        while k < d:
            self.line((x, y + k, 0), (x + w, y + k, 0), .4)
            k += step

    def _windows(self, face, x, y, w, d, h, floor_h):
        floors = int(h / floor_h + 1e-9)
        length = w if face == "left" else d
        for k in range(floors):
            z0, z1 = k * floor_h + floor_h * .32, k * floor_h + floor_h * .78
            u = .35
            while u + .45 <= length - .25:
                if face == "left":
                    pts = [(x + u, y + d, z0), (x + u + .45, y + d, z0), (x + u + .45, y + d, z1), (x + u, y + d, z1)]
                else:
                    pts = [(x + w, y + u, z0), (x + w, y + u + .45, z0), (x + w, y + u + .45, z1), (x + w, y + u, z1)]
                self.poly(pts, self.pal["win"], edge=False)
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
        pal = self.pal
        self.box(x, y, w, d, h, windows=True, floor_h=h)
        m = y + d / 2
        self.poly([(x, y, h), (x + w, y, h), (x + w, m, h + rh), (x, m, h + rh)], pal["roof"])
        self.poly([(x + w, y, h), (x + w, y + d, h), (x + w, m, h + rh)], pal["right"])
        self.poly([(x, y + d, h), (x + w, y + d, h), (x + w, m, h + rh), (x, m, h + rh)], pal["top"])

    def crane(self, x, y, h, jib):
        a = .5
        for dx, dy in ((0, 0), (a, 0), (a, a), (0, a)):
            self.line((x + dx, y + dy, 0), (x + dx, y + dy, h), .9)
        z = 0
        while z < h - .1:
            self.line((x, y + a, z), (x + a, y + a, z + .8), .6)
            self.line((x + a, y, z), (x + a, y + a, z + .8), .6)
            z += .8
        c = y + a / 2
        self.line((x + a + 2.2, c, h), (x - jib, c, h), 1.3)
        self.line((x + a + 2.2, c, h + .45), (x - jib, c, h + .45), .9)
        self.line((x + a / 2, c, h + 2.2), (x - jib, c, h + .45), .8)
        self.line((x + a / 2, c, h + 2.2), (x + a + 2.2, c, h + .45), .8)
        self.line((x - jib * .6, c, h), (x - jib * .6, c, h - 4), .8)

    def svg(self, pad=6):
        x, y = self.minx - pad, self.miny - pad
        w, h = self.maxx - self.minx + 2 * pad, self.maxy - self.miny + 2 * pad
        body = "".join(self.parts)
        if self.pal.get("glow"):
            body = _GLOW.format(b=self.pal["glow"]) + f"<g filter='url(#g)'>{body}</g>"
        return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='{x:.1f} {y:.1f} {w:.1f} {h:.1f}' "
                f"opacity='{self.pal['opacity']}'>{body}</svg>")


def _holo_city():
    s = _Iso(14, HOLO)
    s.slab(-1, -1, 11, 12)
    s.box(0, 0, 3, 3, 9)
    s.box(5, -0.5, 3.2, 3, 6)
    s.house(0, 5, 3.4, 3, 2.4, 1.8)
    s.box(5.2, 4.2, 3, 3, 4)
    s.house(5.4, 8.6, 3, 2.6, 2, 1.5)
    # лучи «проектора» под голограммой
    sx, sy = s.p(5, 6, 0)
    for dx in (-60, -30, 0, 30, 60):
        s.parts.append(f"<line x1='{sx + dx:.1f}' y1='{sy + 40:.1f}' x2='{sx + dx * .35:.1f}' y2='{sy - 20:.1f}' "
                       f"stroke='#22D3EE' stroke-opacity='.25' stroke-width='1'/>")
    return s.svg()


def _dark_block(side):
    s = _Iso(13, DARK)
    heights = [6, 10, 4, 12, 7] if side == "left" else [8, 5, 11, 6, 9]
    for i, h in zip(range(-2, 3), heights):
        s.box(i * 2.7, -i * 2.7, 2.4, 2.4, h)
        if side == "left" and i == -1:
            s.crane(i * 2.7 - 1.4, -i * 2.7 - 1.6, 14, 5)
    for i in range(-2, 3):
        if (i + (side == "right")) % 2:
            s.house(i * 2.7 + 3.6, -i * 2.7 + 3.6, 2.4, 2.2, 1.8, 1.3)
    return s.svg()


def _small_holo_house():
    s = _Iso(9, {**HOLO, "glow": 1.2})
    s.slab(-.6, -.6, 4.6, 4.2)
    s.house(0, 0, 3.4, 3, 2.2, 1.7)
    return s.svg(4)


def _cube():
    s = _Iso(9, {"top": "#7DD3FC", "left": BLUE, "right": "#1D4ED8", "roof": "#7DD3FC",
                 "win": "#fff", "edge": "#BAE6FD", "line": "#fff", "glow": 1.0, "opacity": "1"})
    s.box(0, 0, 1.4, 1.4, 1.4, windows=False)
    return s.svg(3)


# ---------------------------------------------------------------- каркасные небоскрёбы

def _skyline(side):
    """Контуры небоскрёбов с этажами и шпилями, как голограмма."""
    W, H = 640, 620
    towers = ([(20, 70, 330, "flat"), (110, 46, 480, "spire"), (175, 80, 260, "flat"),
               (275, 52, 400, "slant"), (345, 90, 210, "flat"), (455, 60, 330, "spire"), (535, 70, 180, "flat")]
              if side == "left" else
              [(20, 80, 200, "flat"), (120, 56, 360, "slant"), (195, 70, 250, "flat"),
               (285, 64, 520, "spire"), (370, 90, 300, "flat"), (480, 58, 420, "slant"), (560, 60, 230, "flat")])
    parts = []
    for x, w, h, top in towers:
        y = H - h
        if top == "slant":
            outline = f"M{x} {H}V{y + 40}L{x + w} {y}V{H}"
        else:
            outline = f"M{x} {H}V{y}H{x + w}V{H}"
        parts.append(f"<path d='{outline}' stroke-opacity='.75'/>")
        if top == "spire":
            parts.append(f"<path d='M{x + w / 2} {y}V{y - 70}' stroke-opacity='.75'/>")
        for mx in range(x + 12, x + w - 6, 14):  # стеклянные стойки
            parts.append(f"<path d='M{mx} {H}V{y + (40 if top == 'slant' else 0) + 14}' stroke-opacity='.18'/>")
        for fy in range(H - 22, y + 50, -22):  # этажи
            parts.append(f"<path d='M{x} {fy}H{x + w}' stroke-opacity='.12'/>")
    parts.append(f"<path d='M0 {H - .5}H{W}' stroke-opacity='.5'/>")
    body = "".join(parts)
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}' fill='none' stroke='{CYAN}' "
            f"stroke-width='1.2' opacity='.55'>{_GLOW.format(b=1.4)}<g filter='url(#g)'>{body}</g></svg>")


def _floor():
    """Перспективная сетка «пола» внизу экрана."""
    W, H, vx = 1600, 260, 800
    parts = []
    for i in range(-20, 21):
        parts.append(f"<line x1='{vx}' y1='-140' x2='{vx + i * 110}' y2='{H}'/>")
    for k in range(1, 12):
        y = H * (k / 11) ** 1.8
        parts.append(f"<line x1='0' y1='{y:.1f}' x2='{W}' y2='{y:.1f}'/>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}' preserveAspectRatio='none'>"
            "<defs><linearGradient id='f' gradientUnits='userSpaceOnUse' x1='0' y1='0' x2='0' y2='260'>"
            "<stop offset='0' stop-color='#22D3EE' stop-opacity='0'/>"
            "<stop offset='1' stop-color='#22D3EE' stop-opacity='.35'/></linearGradient>"
            f"<clipPath id='c'><rect width='{W}' height='{H}'/></clipPath></defs>"
            f"<g stroke='url(#f)' stroke-width='1' clip-path='url(#c)'>{''.join(parts)}</g></svg>")


def _radar():
    parts = [f"<circle cx='150' cy='150' r='{r}'/>" for r in (30, 60, 90, 120)]
    parts += ["<path d='M150 20V280M20 150H280' stroke-opacity='.4'/>",
              "<path d='M150 150L240 64A120 120 0 0 1 270 150Z' fill='#22D3EE' fill-opacity='.14' stroke='none'/>",
              "<path d='M150 150L240 64' stroke-width='1.6'/>",
              "<circle cx='205' cy='118' r='3' fill='#22D3EE' stroke='none'/>",
              "<circle cx='112' cy='196' r='2.5' fill='#F97316' stroke='none'/>",
              "<path d='M290 40H360M290 56H340M290 72H352' stroke-opacity='.5'/>"]
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 370 300' fill='none' stroke='{CYAN}' "
            f"stroke-width='1' opacity='.38'>{''.join(parts)}</svg>")


def _code():
    rows = ["0101 1100 0011 1010  SYS.IRGETAS v1.0", "CALC.SMETA  >> 3 TECH  // OK", "AREA 080..200 M2  FLOOR 1",
            "PRICE.DB  119 ROWS  2026-11-29", "1010 0110 1101 0001  AI.PARSE  OK", "BUDGET.CHECK  >> RUN"]
    t = "".join(f"<text x='0' y='{14 + i * 18}'>{escape(r)}</text>" for i, r in enumerate(rows))
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 340 120' fill='{CYAN}' opacity='.2' "
            f"font-family='monospace' font-size='11' letter-spacing='1'>{t}</svg>")


def _ruler():
    parts = []
    for i, y in enumerate(range(10, 600, 12)):
        long = i % 5 == 0
        parts.append(f"<path d='M{18 if long else 24} {y}H32'/>")
        if i % 10 == 0:
            parts.append(f"<text x='0' y='{y + 3}' stroke='none' fill='{CYAN}' font-size='8' "
                         f"font-family='monospace'>{(50 - i) // 5 * 5:02d}</text>")
    parts.append("<path d='M32 10V598'/><rect x='30' y='420' width='4' height='120' fill='#22D3EE' stroke='none'/>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 36 610' fill='none' stroke='{CYAN}' "
            f"stroke-width='1' opacity='.45'>{''.join(parts)}</svg>")


def _sphere():
    """Каркасная «геосфера»."""
    pts = ["M60 8L105 34L105 86L60 112L15 86L15 34Z", "M60 8L60 112M15 34L105 86M105 34L15 86",
           "M38 21L82 21L105 60L82 99L38 99L15 60Z", "M38 21L60 60L82 21M15 60H105M38 99L60 60L82 99"]
    body = "".join(f"<path d='{d}'/>" for d in pts)
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 120' fill='none' stroke='{CYAN}' "
            f"stroke-width='1' stroke-linejoin='round' opacity='.35'>{body}</svg>")


def _house_icon():
    """Неоновый домик перед названием (оранжево-голубой)."""
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48' fill='none' stroke-width='3' "
            "stroke-linecap='round' stroke-linejoin='round'>" + _GLOW.format(b=1.2) + "<g filter='url(#g)'>"
            f"<path d='M6 24L24 8L42 24' stroke='{ORANGE}'/><path d='M11 20V40H37V20' stroke='{ORANGE}'/>"
            f"<path d='M20 40V29H28V40' stroke='{CYAN}'/><path d='M8 43H40' stroke='{CYAN}'/></g></svg>")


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


def _corners(c1, c2, size=22, t=2):
    """Уголки рамки: левые цветом c1, правые цветом c2 (для background)."""
    out = []
    for color, hx, vy in ((c1, "left", "top"), (c2, "right", "top"), (c1, "left", "bottom"), (c2, "right", "bottom")):
        g = f"linear-gradient({color}, {color})"
        out.append(f"{g} {hx} {vy} / {size}px {t}px no-repeat")
        out.append(f"{g} {hx} {vy} / {t}px {size}px no-repeat")
    return ",\n        ".join(out)


# ---------------------------------------------------------------- CSS

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Exo+2:wght@500;600;700;800&family=Onest:wght@400;500;600;700&display=swap');

:root {
    --irg-cyan: #22D3EE;
    --irg-blue: #3B82F6;
    --irg-orange: #F97316;
    --irg-ink: #E3F2FF;
    --irg-muted: #8FA8C6;
    --irg-panel: rgba(9, 23, 40, .48);      /* панели полупрозрачные: виден фон */
    --irg-panel-2: rgba(14, 42, 70, .5);
    --irg-field: rgba(6, 18, 33, .6);
    --irg-line: rgba(34, 211, 238, .55);
    --irg-glow: 0 0 0 1px rgba(34, 211, 238, .12), 0 0 22px rgba(34, 211, 238, .28), inset 0 0 26px rgba(34, 211, 238, .08);
    --irg-head: 'Exo 2', 'Onest', system-ui, sans-serif;
    --irg-font: 'Onest', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
}

/* шрифт (иконки Streamlit не трогаем) */
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp th, .stApp td,
[data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"], [data-testid="stMetricLabel"], .irg-note {
    font-family: var(--irg-font);
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp button, [data-testid="stMetricValue"] { font-family: var(--irg-head); }
.stApp { color: var(--irg-ink); }

/* ---------- фон на весь экран ---------- */
.stApp {
    background-color: #050C16;
    background-image:
        __CODE__,
        __RADAR__,
        __SPHERE__,
        __RULER__,
        __DARK_L__,
        __DARK_R__,
        __SKY_L__,
        __SKY_R__,
        __FLOOR__,
        linear-gradient(rgba(34, 211, 238, .045) 1px, transparent 1px),
        linear-gradient(90deg, rgba(34, 211, 238, .045) 1px, transparent 1px),
        radial-gradient(900px 600px at 50% 35%, rgba(30, 90, 160, .35), transparent 70%),
        linear-gradient(180deg, #071426 0%, #050C16 100%);
    background-size: 340px auto, 300px auto, 120px auto, 36px auto, 360px auto, 360px auto,
        560px auto, 560px auto, 100% 200px, 64px 64px, 64px 64px, auto, auto;
    background-position:
        left 3% top 40px, right 3% top 40px, right 14% top 46%, left 1% top 30%,
        left 0 bottom 0, right 0 bottom 0,
        left -40px bottom 120px, right -40px bottom 120px, center bottom,
        0 0, 0 0, 0 0, 0 0;
    background-repeat: no-repeat, no-repeat, no-repeat, no-repeat, no-repeat, no-repeat,
        no-repeat, no-repeat, no-repeat, repeat, repeat, no-repeat, no-repeat;
}
/* на экранах поуже убираем то, что легло бы под текст */
@media (max-width: 1100px) {
    .stApp { background-size: 0 0, 0 0, 0 0, 0 0, 260px auto, 260px auto,
        380px auto, 380px auto, 100% 160px, 64px 64px, 64px 64px, auto, auto; }
}
@media (max-width: 640px) {
    .stApp { background-size: 0 0, 0 0, 0 0, 0 0, 0 0, 0 0,
        0 0, 0 0, 100% 120px, 48px 48px, 48px 48px, auto, auto; }
}
header[data-testid="stHeader"],
[data-testid="stAppViewContainer"], [data-testid="stMain"], .stMain { background: transparent; }

/* центральная часть растянута почти на весь экран, по краям виден фон */
.stApp [data-testid="stMainBlockContainer"], .stApp .block-container {
    max-width: min(94vw, 2200px) !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
}
@media (max-width: 640px) {
    .stApp [data-testid="stMainBlockContainer"], .stApp .block-container {
        max-width: 100% !important;
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }
}

/* ---------- шапка: тёмная панель с неоновой рамкой, голограммой и уголками ---------- */
div[data-testid="stHeading"]:has(h1) {
    position: relative;
    margin: 16px 8px 6px;
    padding: 40px 34px;
    min-height: 200px;
    display: flex;
    align-items: center;
    border: 1.5px solid var(--irg-line);
    border-radius: 14px;
    background:
        __HOLO__ right 22px center / auto 92% no-repeat,
        linear-gradient(160deg, var(--irg-panel-2), rgba(6, 18, 33, .42));
    box-shadow: var(--irg-glow);
}
div[data-testid="stHeading"]:has(h1)::before {
    content: "";
    position: absolute;
    inset: -11px;
    pointer-events: none;
    background:
        __CORNERS_HERO__;
}
div[data-testid="stHeading"]:has(h1) h1 {
    color: #F3FBFF;
    font-weight: 800;
    letter-spacing: .01em;
    text-shadow: -1.5px 0 rgba(255, 70, 140, .45), 1.5px 0 rgba(34, 211, 238, .6), 0 0 18px rgba(34, 211, 238, .55);
}
div[data-testid="stHeading"]:has(h1) h1::before {   /* неоновый домик */
    content: "";
    display: inline-block;
    width: 1.15em;
    height: 1.15em;
    margin-right: .45em;
    vertical-align: -0.16em;
    background: __HOUSE_ICON__ center / contain no-repeat;
}
@media (max-width: 640px) {
    div[data-testid="stHeading"]:has(h1) {
        background-size: auto 58%, auto;
        background-position: right 10px bottom 8px, 0 0;
        align-items: flex-start;
        min-height: 210px;
        padding: 26px 22px;
    }
}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--irg-muted); }

/* ---------- заголовки шагов ---------- */
div[data-testid="stHeading"] h3 {
    color: #F3FBFF;
    font-weight: 700;
    letter-spacing: .01em;
    margin-top: 1.4rem;
}
div[data-testid="stHeading"] h3::before {
    content: "";
    display: inline-block;
    width: 24px;
    height: 28px;
    margin-right: 12px;
    vertical-align: -4px;
    background: __CUBE__ center / contain no-repeat;
}

/* ---------- форма шага 1: панель с выступом сверху, индикатором и срезанным углом ---------- */
div[data-testid="stForm"] {
    position: relative;
    margin-top: 18px;
    padding: 1.6rem 1.4rem 1.2rem;
    border: 1.5px solid var(--irg-line);
    border-radius: 14px;
    background:
        linear-gradient(135deg, transparent 50%, rgba(34, 211, 238, .75) 50%) right 6px bottom 6px / 18px 18px no-repeat,
        repeating-linear-gradient(115deg, rgba(34, 211, 238, .9) 0 5px, transparent 5px 9px) right 30px top 18px / 92px 10px no-repeat,
        var(--irg-panel);
    box-shadow: var(--irg-glow);
}
div[data-testid="stForm"]::before {  /* светящийся выступ по центру сверху */
    content: "";
    position: absolute;
    top: -2px;
    left: 50%;
    transform: translateX(-50%);
    width: 42%;
    height: 12px;
    background: linear-gradient(90deg, #0891B2, var(--irg-cyan), #0891B2);
    clip-path: polygon(0 0, 100% 0, 94% 100%, 6% 100%);
    box-shadow: 0 0 14px var(--irg-cyan);
    filter: drop-shadow(0 0 8px rgba(34, 211, 238, .8));
}

/* ---------- поля ввода: левая колонка голубая, правая оранжевая ---------- */
.stApp [data-baseweb="input"],
.stApp [data-baseweb="textarea"],
.stApp [data-baseweb="select"] > div {
    background: var(--irg-field) !important;
    border: 1.5px solid rgba(34, 211, 238, .65) !important;
    border-radius: 9px !important;
    box-shadow: 0 0 10px rgba(34, 211, 238, .14), inset 0 0 12px rgba(34, 211, 238, .06);
    transition: box-shadow .15s ease, border-color .15s ease;
}
.stApp [data-baseweb="input"] input, .stApp [data-baseweb="textarea"] textarea { background: transparent !important; color: var(--irg-ink); }
.stApp [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(2)
    :is([data-testid="stNumberInput"], [data-testid="stSelectbox"], [data-testid="stTextInput"])
    :is([data-baseweb="input"], [data-baseweb="select"] > div) {
    border-color: rgba(249, 115, 22, .8) !important;
    box-shadow: 0 0 10px rgba(249, 115, 22, .18), inset 0 0 12px rgba(249, 115, 22, .07);
}
.stApp [data-testid="stMultiSelect"] [data-baseweb="select"] > div { border-color: rgba(59, 130, 246, .85) !important; }
.stApp [data-baseweb="input"]:focus-within,
.stApp [data-baseweb="textarea"]:focus-within,
.stApp [data-baseweb="select"] > div:focus-within {
    border-color: var(--irg-cyan) !important;
    box-shadow: 0 0 0 3px rgba(34, 211, 238, .18), 0 0 18px rgba(34, 211, 238, .35);
}
.stApp label p { color: #CFE3F7; }
/* выбранные технологии: синий, бирюзовый, оранжевый */
.stApp span[data-baseweb="tag"] {
    border-radius: 7px !important;
    border: 1px solid rgba(59, 130, 246, .9) !important;
    background: rgba(37, 99, 235, .35) !important;
}
.stApp span[data-baseweb="tag"]:nth-of-type(3n+2) { border-color: rgba(20, 184, 166, .9) !important; background: rgba(13, 148, 136, .35) !important; }
.stApp span[data-baseweb="tag"]:nth-of-type(3n) { border-color: rgba(249, 115, 22, .9) !important; background: rgba(194, 65, 12, .38) !important; }
.stApp span[data-baseweb="tag"], .stApp span[data-baseweb="tag"] * { color: #F3FBFF !important; }

/* ---------- кнопки ---------- */
.stApp [data-testid="stFormSubmitButton"] { display: flex; justify-content: center; }
.stApp button[data-testid="stBaseButton-secondary"],
.stApp button[data-testid="stBaseButton-primary"],
.stApp button[data-testid="stBaseButton-secondaryFormSubmit"],
.stApp button[data-testid="stBaseButton-primaryFormSubmit"] {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: .75rem 2.2rem;
    border: 2px solid var(--irg-orange);
    border-radius: 9px;
    color: #E9FCFF;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: .08em;
    background:
        __CORNERS_BTN__,
        repeating-linear-gradient(135deg, rgba(249, 115, 22, .20) 0 6px, rgba(249, 115, 22, .05) 6px 12px),
        linear-gradient(180deg, #2B1507, #170B04);
    box-shadow: 0 0 18px rgba(249, 115, 22, .45), inset 0 0 14px rgba(249, 115, 22, .22);
    transition: box-shadow .15s ease, transform .15s ease, filter .15s ease;
}
.stApp button[data-testid^="stBaseButton-secondary"] p,
.stApp button[data-testid^="stBaseButton-primary"] p {
    color: #E9FCFF;
    font-family: var(--irg-head);
    font-weight: 800;
    font-size: 1.02rem;
    text-shadow: 0 0 8px rgba(34, 211, 238, .75);
}
.stApp button[data-testid^="stBaseButton-secondary"]:hover:not(:disabled),
.stApp button[data-testid^="stBaseButton-primary"]:hover:not(:disabled) {
    filter: brightness(1.12);
    box-shadow: 0 0 28px rgba(249, 115, 22, .65), inset 0 0 18px rgba(249, 115, 22, .3);
    transform: translateY(-1px);
}
.stApp button[data-testid^="stBaseButton-secondary"]:disabled,
.stApp button[data-testid^="stBaseButton-primary"]:disabled {
    border-color: #3A4A5E;
    background: #0E1B2B;
    box-shadow: none;
    opacity: 1;
    cursor: not-allowed;
}
.stApp button[data-testid^="stBaseButton"]:disabled p { color: #6B7F98; text-shadow: none; }

/* иконки на кнопках: каска, калькулятор, скачивание, обновить */
.stApp button[data-testid$="FormSubmit"]::before,
.stApp [data-testid="stButton"] button::before,
.stApp [data-testid="stDownloadButton"] button::before {
    content: "";
    display: inline-block;
    flex: none;
    width: 19px;
    height: 19px;
    margin-right: 10px;
    background-color: currentColor;
    filter: drop-shadow(0 0 4px rgba(34, 211, 238, .8));
    -webkit-mask: var(--irg-icon) center / contain no-repeat;
    mask: var(--irg-icon) center / contain no-repeat;
}
.stApp button[data-testid$="FormSubmit"] { --irg-icon: __ICON_HELMET__; }
.stApp [data-testid="stButton"] button { --irg-icon: __ICON_CALC__; }
.stApp [data-testid="stDownloadButton"] button { --irg-icon: __ICON_DOWNLOAD__; }
.stApp [class*="st-key-pdf_card"] [data-testid="stButton"] button { --irg-icon: __ICON_RESTART__; }

/* «Скачать PDF» голубая, «Начать заново» тихая */
.stApp [data-testid="stDownloadButton"] button {
    border-color: var(--irg-cyan);
    background:
        __CORNERS_BTN2__,
        repeating-linear-gradient(135deg, rgba(34, 211, 238, .16) 0 6px, rgba(34, 211, 238, .04) 6px 12px),
        linear-gradient(180deg, #072536, #04141F);
    box-shadow: 0 0 18px rgba(34, 211, 238, .4), inset 0 0 14px rgba(34, 211, 238, .2);
}
.stApp [class*="st-key-pdf_card"] [data-testid="stButton"] button {
    border: 1.5px solid rgba(34, 211, 238, .5);
    background: rgba(6, 18, 33, .45);
    box-shadow: none;
}
.stApp [class*="st-key-pdf_card"] [data-testid="stButton"] button p { text-shadow: none; }

/* ---------- карточки с итогом по технологиям ---------- */
div[data-testid="stMetric"] {
    position: relative;
    overflow: hidden;
    padding: 16px 16px 12px;
    border: 1.5px solid var(--irg-line);
    border-radius: 12px;
    background: var(--irg-panel);
    box-shadow: var(--irg-glow);
}
div[data-testid="stMetric"]::before {
    content: "";
    position: absolute;
    left: 0; right: 0; top: 0;
    height: 3px;
    background: linear-gradient(90deg, var(--irg-orange), var(--irg-cyan));
    box-shadow: 0 0 10px var(--irg-cyan);
}
div[data-testid="stMetricLabel"] p { color: var(--irg-muted); font-size: .85rem; }
div[data-testid="stMetricValue"] {
    color: #F3FBFF;
    font-weight: 800;
    font-size: 1.4rem;
    text-shadow: 0 0 12px rgba(34, 211, 238, .55);
}
div[data-testid="stMetricValue"] > div,
div[data-testid="stMetricLabel"] > div,
div[data-testid="stMetricLabel"] p {
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
}

/* ---------- сообщения: неоновая полоса цвета состояния ---------- */
div[data-testid="stAlert"] > div { border-radius: 10px; border: 1px solid rgba(255, 255, 255, .08); }
div[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) > div { border-left: 4px solid #34D399; box-shadow: 0 0 14px rgba(52, 211, 153, .18); }
div[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) > div { border-left: 4px solid var(--irg-orange); box-shadow: 0 0 14px rgba(249, 115, 22, .2); }
div[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) > div { border-left: 4px solid #F87171; box-shadow: 0 0 14px rgba(248, 113, 113, .2); }
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) > div {
    background: rgba(34, 211, 238, .08);
    border-left: 4px solid var(--irg-cyan);
    box-shadow: 0 0 14px rgba(34, 211, 238, .18);
}

/* ---------- таблицы ---------- */
div[data-testid="stDataFrame"] {
    border: 1.5px solid var(--irg-line);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: var(--irg-glow);
}
.stApp [data-testid="stMarkdownContainer"] table {
    border-collapse: separate;
    border-spacing: 0;
    border: 1.5px solid var(--irg-line);
    border-radius: 12px;
    background: var(--irg-panel);
    box-shadow: var(--irg-glow);
}
.stApp [data-testid="stMarkdownContainer"] th {
    background: rgba(34, 211, 238, .12);
    color: #A5F3FC;
    font-weight: 700;
    border: none;
    border-bottom: 1px solid rgba(34, 211, 238, .35);
}
.stApp [data-testid="stMarkdownContainer"] td { border: none; border-bottom: 1px solid rgba(34, 211, 238, .1); color: var(--irg-ink); }
.stApp [data-testid="stMarkdownContainer"] tr:last-child td { border-bottom: none; }
.stApp [data-testid="stMarkdownContainer"] tbody tr:nth-child(even) td { background: rgba(255, 255, 255, .025); }
/* ссылки синие и подчёркнутые (исправление 5) */
.stApp [data-testid="stMarkdownContainer"] a { color: #60A5FA; text-decoration: underline; text-underline-offset: 2px; }

/* ---------- раскрывающиеся блоки ---------- */
div[data-testid="stExpander"] {
    border: 1.5px solid rgba(34, 211, 238, .4);
    border-radius: 12px;
    overflow: hidden;
    background: var(--irg-panel);
    box-shadow: 0 0 14px rgba(34, 211, 238, .14);
}
div[data-testid="stExpander"] details { border: none !important; }
div[data-testid="stExpander"] summary { font-weight: 600; transition: background .15s ease; }
div[data-testid="stExpander"] summary:hover { background: rgba(34, 211, 238, .08); color: #A5F3FC; }

/* ---------- рекомендация ИИ и карточка «Готово» ---------- */
[class*="st-key-rec_card"] {
    border-radius: 14px;
    border-left: 4px solid var(--irg-cyan) !important;
    background: var(--irg-panel);
    box-shadow: var(--irg-glow);
}
[class*="st-key-rec_card"] h1, [class*="st-key-rec_card"] h2,
[class*="st-key-rec_card"] h3, [class*="st-key-rec_card"] h4 {
    color: #A5F3FC;
    font-size: 1.08rem;
    font-weight: 700;
    margin-top: .8rem;
}
[class*="st-key-pdf_card"] {
    border-radius: 14px;
    background:
        __SMALL_HOLO__ right 16px bottom 10px / 96px no-repeat,
        linear-gradient(160deg, var(--irg-panel-2), rgba(6, 18, 33, .42));
    box-shadow: var(--irg-glow);
}

/* пометка «оценка ориентировочная» */
.irg-note {
    background: rgba(6, 18, 33, .5);
    border: 1px solid rgba(34, 211, 238, .3);
    border-left: 4px solid var(--irg-orange);
    border-radius: 10px;
    padding: 12px 14px;
    color: var(--irg-ink);
    margin-bottom: 12px;
}
</style>
"""

_PICTURES = {
    "HOLO": _holo_city(), "SMALL_HOLO": _small_holo_house(), "CUBE": _cube(), "HOUSE_ICON": _house_icon(),
    "DARK_L": _dark_block("left"), "DARK_R": _dark_block("right"),
    "SKY_L": _skyline("left"), "SKY_R": _skyline("right"), "FLOOR": _floor(),
    "RADAR": _radar(), "CODE": _code(), "RULER": _ruler(), "SPHERE": _sphere(),
    "ICON_HELMET": ICON_HELMET, "ICON_CALC": ICON_CALC, "ICON_DOWNLOAD": ICON_DOWNLOAD, "ICON_RESTART": ICON_RESTART,
}
for _name, _svg in _PICTURES.items():
    CSS = CSS.replace(f"__{_name}__", _url(_svg))
CSS = CSS.replace("__CORNERS_HERO__", _corners(CYAN, ORANGE, 26, 2))
CSS = CSS.replace("__CORNERS_BTN__", _corners("rgba(34,211,238,.95)", "rgba(34,211,238,.95)", 10, 2).replace(
    " left top", " left 6px top 6px").replace(" right top", " right 6px top 6px").replace(
    " left bottom", " left 6px bottom 6px").replace(" right bottom", " right 6px bottom 6px"))
CSS = CSS.replace("__CORNERS_BTN2__", _corners("rgba(249,115,22,.95)", "rgba(249,115,22,.95)", 10, 2).replace(
    " left top", " left 6px top 6px").replace(" right top", " right 6px top 6px").replace(
    " left bottom", " left 6px bottom 6px").replace(" right bottom", " right 6px bottom 6px"))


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
    """Пометка с оранжевой полосой слева (текст берётся из texts.py)."""
    st.markdown(f'<div class="irg-note">{escape(text)}</div>', unsafe_allow_html=True)
