"""Оформление сайта IRGETAS (автор: Даурен).

Цвета те же, что в .streamlit/config.toml:
  основной зелёный #1F6F5C, фон блоков #EEF4F1, рамки #C9D8D2, текст #1B2A26.

В app.py:  apply_style()  один раз вверху, card("имя") для цветной карточки.
"""
from html import escape

import streamlit as st

CSS = """
<style>
:root { --irg-pri:#1F6F5C; --irg-sec:#EEF4F1; --irg-bd:#C9D8D2; --irg-ink:#1B2A26; }

/* заголовки шагов */
h1, h2, h3 { color: var(--irg-pri); }
div[data-testid="stHeading"] h3,
div[data-testid="stHeadingWithActionElements"] h3 {
    border-left: 5px solid var(--irg-pri);
    padding-left: 10px;
    margin-top: 1.2rem;
}

/* карточки с итогом по технологиям: текст больше не обрезается */
div[data-testid="stMetric"] {
    background: var(--irg-sec);
    border: 1px solid var(--irg-bd);
    border-radius: 12px;
    padding: 12px 14px;
}
div[data-testid="stMetricValue"] { color: var(--irg-pri); font-weight: 700; }
div[data-testid="stMetricValue"] > div,
div[data-testid="stMetricLabel"] > div,
div[data-testid="stMetricLabel"] p {
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
}
div[data-testid="stMetricValue"] { font-size: 1.45rem; }

/* раскрывающиеся блоки со сметой */
div[data-testid="stExpander"] {
    border: 1px solid var(--irg-bd);
    border-radius: 12px;
    overflow: hidden;
}
div[data-testid="stExpander"] summary { background: var(--irg-sec); font-weight: 600; }

/* таблицы и сообщения */
div[data-testid="stDataFrame"] { border: 1px solid var(--irg-bd); border-radius: 10px; }
div[data-testid="stAlert"] { border-radius: 12px; }

/* кнопки */
button[data-testid^="stBaseButton"] {
    border: 1px solid var(--irg-pri);
    color: var(--irg-pri);
    border-radius: 10px;
    font-weight: 600;
}
button[data-testid^="stBaseButton"]:hover:not(:disabled) {
    background: var(--irg-pri);
    color: #fff;
}
button[data-testid^="stBaseButton"]:hover:not(:disabled) p { color: #fff; }
button[data-testid^="stBaseButton"]:disabled { opacity: .45; }
[data-testid="stDownloadButton"] button {
    background: var(--irg-pri);
    color: #fff;
}
[data-testid="stDownloadButton"] button p { color: #fff; }

/* карточки: рекомендация ИИ и результат */
[class*="st-key-rec_card"], [class*="st-key-pdf_card"] {
    background: var(--irg-sec);
    border-radius: 14px;
}
[class*="st-key-rec_card"] { border-left: 6px solid var(--irg-pri); }

/* пометка «ориентировочно» */
.irg-note {
    background: #fff;
    border: 1px solid var(--irg-bd);
    border-left: 5px solid var(--irg-pri);
    border-radius: 10px;
    padding: 12px 14px;
    color: var(--irg-ink);
    margin-bottom: 12px;
}
</style>
"""


def apply_style():
    """Подключает цвета и оформление. Вызывать один раз вверху app.py."""
    st.markdown(CSS, unsafe_allow_html=True)


def card(key):
    """Цветная карточка-контейнер: with card("rec_card"): ..."""
    try:
        return st.container(border=True, key=key)
    except TypeError:  # старая версия Streamlit без параметра key
        return st.container(border=True)


def note(text):
    """Пометка с зелёной полосой слева (текст берётся из texts.py)."""
    st.markdown(f'<div class="irg-note">{escape(text)}</div>', unsafe_allow_html=True)
