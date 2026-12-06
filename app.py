import streamlit as st

import inspect

from calc import (
    DataError, budget_verdicts, calculate, load_tech_info, offers_for_items, package_offers, stage_comparison,
)
from fmt import date_ru, esc, link, md_table, mln_range, money, money_range, num
from llm import LLMError, explain, extract_params
from screen5 import show_screen_5
from style import apply_style, card

st.set_page_config(page_title="IRGETAS", page_icon="🏠", layout="centered")
apply_style()

# широкие Markdown-таблицы (смета со ссылками) прокручиваются по горизонтали, а не обрезаются
st.markdown(
    """
    <style>
    [data-testid="stMarkdownContainer"] table, .stMarkdown table {
        display: block; max-width: 100%; overflow-x: auto; font-size: 0.85rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🏠 IRGETAS")
st.caption("ИИ-помощник частного застройщика: технология, смета и план действий. Алматы, дома 80–200 м²")

if "ver" not in st.session_state:
    st.session_state["ver"] = 0


def has(x):
    return x is not None and x == x  # не None и не NaN


# Шаг 1. Запрос словами (функция 1: ИИ извлекает параметры)
with st.form("request_form"):
    st.subheader("1. Опишите дом")
    description = st.text_area(
        "Описание обычными словами",
        placeholder="Например: двухэтажный дом 120 м² в Алматы, 3 спальни, бюджет до 40 млн тг, хочу построить за год",
        height=120,
    )

    st.markdown("**Или заполните параметры вручную** (если описание пустое)")
    col1, col2 = st.columns(2)
    with col1:
        city = st.selectbox("Город", ["Алматы"])
        area = st.number_input("Площадь, м²", min_value=80, max_value=200, value=120, step=5)
        floors = st.selectbox("Этажность", [1, 2], format_func=lambda n: f"{n} этаж" if n == 1 else f"{n} этажа")
    with col2:
        budget = st.number_input("Бюджет, млн тг", min_value=0.0, value=0.0, step=1.0)
        deadline = st.selectbox("Желаемый срок", ["Не важно", "До 6 месяцев", "До 1 года", "Больше года"])
        technology = st.multiselect(
            "Технологии для сравнения",
            ["Газоблок", "Кирпич", "Каркас"],
            default=["Газоблок", "Кирпич", "Каркас"],
        )
    wishes = st.text_input("Пожелания (необязательно)", placeholder="гараж, тёплый пол, мансарда...")

    submitted = st.form_submit_button("Продолжить")

if submitted:
    params = None
    if description.strip():
        with st.spinner("ИИ разбирает описание…"):
            try:
                ai = extract_params(description)
                params = {
                    "city": ai["city"],
                    "area": ai["area"],
                    "floors": ai["floors"],
                    "budget_mln": ai["budget_kzt"] / 1_000_000 if ai["budget_kzt"] else None,
                    "wishes": ai["wishes"] or wishes,
                }
            except LLMError as e:
                st.error(str(e))
    else:
        params = {
            "city": city,
            "area": float(area),
            "floors": floors,
            "budget_mln": budget if budget > 0 else None,
            "wishes": wishes,
        }
    if params:
        params["deadline"] = deadline
        params["technologies"] = technology
        st.session_state["params"] = params
        st.session_state["ver"] += 1  # новые ключи полей, чтобы они обновились
        st.session_state["calc_done"] = False

# Шаг 2. Подтверждение параметров
if "params" in st.session_state:
    p = st.session_state["params"]
    v = st.session_state["ver"]

    st.subheader("2. Проверьте параметры")
    st.caption("Исправьте, если ИИ ошибся. Поля с ⚠️ нужно заполнить.")

    def label(text, value):
        return f"⚠️ {text} — заполните" if value is None else text

    c1, c2 = st.columns(2)
    with c1:
        city_v = st.text_input(label("Город", p["city"]), value=p["city"] or "", key=f"city_{v}")
        area_v = st.number_input(label("Площадь, м²", p["area"]), min_value=1.0, step=5.0, value=p["area"], key=f"area_{v}")
    with c2:
        floors_v = st.number_input(label("Этажность", p["floors"]), min_value=1, max_value=10, step=1, value=p["floors"], key=f"floors_{v}")
        budget_v = st.number_input(label("Бюджет, млн тг", p["budget_mln"]), min_value=0.0, step=1.0, value=p["budget_mln"], key=f"budget_{v}")
    wishes_v = st.text_input("Пожелания", value=p["wishes"] or "", key=f"wishes_{v}")

    ready = bool(city_v.strip()) and area_v is not None and floors_v is not None and budget_v is not None and budget_v > 0
    if st.button("Рассчитать", disabled=not ready):
        st.session_state["calc_done"] = True

    # Шаг 3. Сравнение технологий
    if st.session_state.get("calc_done") and ready:
        st.subheader("3. Сравнение технологий")
        try:
            table, totals, price_date = calculate(
                {"area": area_v, "floors": int(floors_v), "technologies": p["technologies"]}
            )
        except DataError as e:
            st.error(f"Не удалось рассчитать: {e}")
            st.stop()
        except Exception:
            st.error("Не удалось выполнить расчёт. Проверьте таблицы цен в папке data.")
            st.stop()

        budget_tg = budget_v * 1_000_000
        offers = package_offers(area_v, p["technologies"])
        verdicts = budget_verdicts(budget_tg, totals, offers)  # единый расчёт для карточек, ИИ и PDF

        cols = st.columns(len(totals))
        for col, (_, t) in zip(cols, totals.iterrows()):
            vd = verdicts["по_технологиям"][t["технология"]]
            smeta, turnkey = vd["смета"]["статус"], vd["под_ключ"]["статус"]
            with col:
                st.markdown(f"**{t['технология']}**")
                st.metric("Смета «от — до»", mln_range(t["от, ₸"], t["до, ₸"]))
                if smeta == "не_хватает":
                    st.error("Не укладывается в бюджет даже по учтённым позициям")
                elif smeta == "внутри_диапазона":
                    st.warning("Бюджет внутри диапазона сметы")
                elif turnkey == "не_хватает":
                    st.warning("Смета укладывается, но предложения «под ключ» дороже бюджета")
                elif turnkey == "частично":
                    st.warning("Смета укладывается, на часть предложений «под ключ» не хватит")
                else:
                    st.success("Укладывается в бюджет")
                items = vd["под_ключ"]["предложения"]
                if items:
                    st.caption(
                        "Дом «под ключ» у подрядчиков: "
                        + mln_range(min(i["итого"] for i in items), max(i["итого"] for i in items))
                    )
                st.caption(
                    f"Позиций: {t['позиций']}. Полная цена: {t['с ценой']}, "
                    f"частичная ставка: {t['частично']}, без цены: {t['без цены']}."
                )

        st.info(verdicts["общий_вывод"])

        st.caption(
            f"Оценка ориентировочная, цены на {date_ru(price_date)}. Часть позиций оценена по частичным ставкам, "
            "поэтому реальная стоимость может быть выше. Количества для учебной ведомости (дом 100 м²) "
            "пересчитаны на ваши параметры по допущениям."
        )

        st.markdown("**Сравнение по этапам**")
        st.dataframe(stage_comparison(table), hide_index=True)

        if len(offers):
            st.markdown("**Предложения подрядчиков «под ключ»** (отдельно от сметы, с ней не суммируются)")
            rows = []
            for tech in totals["технология"]:
                for i in verdicts["по_технологиям"][tech]["под_ключ"]["предложения"]:
                    diff = (f"запас {money(i['разница'])}" if i["разница"] >= 0
                            else f"не хватает {money(-i['разница'])}")
                    rows.append([
                        esc(tech), esc(i["поставщик"]), ("от " if i["от"] else "") + money(i["итого"]),
                        diff, link("Страница подрядчика", i["источник"]),
                    ])
            st.markdown(md_table(["Технология", "Подрядчик", "Цена для вашего дома", "Разница с бюджетом", "Источник"], rows))

        # Шаг 4. Объяснение и план от ИИ
        st.subheader("4. Рекомендация и план действий")
        key = "|".join(str(x) for x in (
            city_v, area_v, floors_v, budget_v, wishes_v, p["deadline"], ",".join(p["technologies"]),
        ))
        if st.session_state.get("explain_key") != key:
            with st.spinner("Готовим рекомендацию…"):
                try:
                    explain_params = {
                        "area": area_v, "floors": int(floors_v), "city": city_v.strip(),
                        "budget_tg": budget_tg, "wishes": wishes_v, "deadline": p["deadline"],
                    }
                    text = explain(explain_params, totals, table, load_tech_info(p["technologies"]), price_date, verdicts)
                    st.session_state["explain_key"] = key
                    st.session_state["explain_text"] = text
                except LLMError as e:
                    st.session_state.pop("explain_key", None)
                    st.error(str(e))
                except Exception:
                    st.session_state.pop("explain_key", None)
                    st.error("Не удалось подготовить рекомендацию. Нажмите «Рассчитать» ещё раз.")
        if st.session_state.get("explain_key") == key:
            with card("rec_card"):
                st.markdown(st.session_state["explain_text"])
            st.caption("Рекомендация подготовлена ИИ по данным расчёта и таблиц проекта. Это не окончательная стоимость строительства.")

        st.markdown("**Смета по этапам и источники цен**")
        for _, t in totals.iterrows():
            tech = t["технология"]
            sub = table[table["технология"] == tech]
            offs = offers_for_items(sub["item_id"].unique(), tech)
            with st.expander(f"Смета по этапам: {tech}"):
                stage_rows = [
                    {"Этап": stage[:1].upper() + stage[1:], "Стоимость": money_range(g["от, ₸"].sum(), g["до, ₸"].sum())}
                    for stage, g in sub.groupby("этап", sort=False)
                ]
                stage_rows.append({"Этап": "Итого по учтённым позициям", "Стоимость": money_range(sub["от, ₸"].sum(), sub["до, ₸"].sum())})
                st.dataframe(stage_rows, hide_index=True)

                st.markdown("**Позиции, поставщики и источники цен**")
                rows = []
                for _, r in sub.iterrows():
                    price = money_range(r["цена от"], r["цена до"]) if has(r["цена от"]) and has(r["цена до"]) else "—"
                    sources = " · ".join(
                        f"{esc(o['поставщик'])} ({money(o['цена'])}): {link(o['название'], o['ссылка'])}"
                        for o in offs.get(r["item_id"], [])
                    ) or "—"
                    rows.append([
                        esc(r["этап"][:1].upper() + r["этап"][1:]), esc(r["позиция"]), num(r["кол-во"]), esc(r["ед."]),
                        price, money_range(r["от, ₸"], r["до, ₸"]), esc(r["статус"]), sources,
                    ])
                st.markdown(md_table(
                    ["Этап", "Позиция", "Кол-во", "Ед.", "Цена за ед.", "Стоимость", "Статус", "Поставщики и ссылки"], rows
                ))

        # Шаг 5. Результат и PDF (экран 5)
        if st.session_state.get("explain_key") == key:
            screen_args = (
                {
                    "area": area_v, "floors": int(floors_v), "city": city_v.strip(),
                    "budget_tg": budget_tg, "wishes": wishes_v, "deadline": p["deadline"],
                },
                totals, table, st.session_state["explain_text"], price_date,
            )
            if "verdicts" in inspect.signature(show_screen_5).parameters:
                show_screen_5(*screen_args, verdicts=verdicts)  # PDF использует те же выводы по бюджету
            else:
                show_screen_5(*screen_args)
