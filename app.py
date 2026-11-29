import streamlit as st

from llm import LLMError, extract_params

st.set_page_config(page_title="IRGETAS", page_icon="🏠", layout="centered")

st.title("🏠 IRGETAS")
st.caption("ИИ-помощник частного застройщика: технология, смета и план действий. Алматы, дома 80–200 м²")

st.info("Прототип: ИИ разбирает описание дома. Расчёт сметы подключается следующим шагом.")

if "ver" not in st.session_state:
    st.session_state["ver"] = 0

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
    if not ready:
        st.warning("Заполните все поля с ⚠️, чтобы продолжить.")

    if st.button("Рассчитать", disabled=not ready):
        st.success("Параметры подтверждены.")
        st.json(
            {
                "city": city_v,
                "area_m2": area_v,
                "floors": floors_v,
                "budget_mln_tg": budget_v,
                "wishes": wishes_v,
                "deadline": p["deadline"],
                "technologies": p["technologies"],
            }
        )
        st.warning("Следующие шаги пока не реализованы: смета с источниками цен, план действий, PDF-отчёт.")
