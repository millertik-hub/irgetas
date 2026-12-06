"""Экран 5: результат и кнопка «Скачать PDF» (автор: Даурен).

Подключение в app.py: см. блок «Шаг 5» в конце app.py.
Все надписи берутся из texts.py, PDF собирает report.py, цвета в style.py.
"""
import streamlit as st

import texts
from fmt import date_ru
from style import card, note


def show_screen_5(params, totals, table, explanation, price_date):
    st.subheader(f"5. {texts.S5_TITLE}")

    with card("pdf_card"):
        note(texts.S5_DISCLAIMER.format(date=date_ru(price_date) if price_date else texts.S5_NO_DATE))

        try:
            from report import build_pdf  # импорт здесь: сбой PDF не ломает шаги 1–4
            pdf = build_pdf(params, totals, table, explanation, price_date)
        except Exception:
            st.error(texts.ERR_PDF)  # результат остаётся на экране
            return

        st.download_button(
            label=texts.S5_PDF_BUTTON,
            data=pdf,
            file_name=texts.S5_PDF_FILENAME,
            mime="application/pdf",
        )

        if st.button(texts.S5_RESTART):
            st.session_state.clear()
            st.rerun()
