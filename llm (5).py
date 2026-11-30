"""Работа с ИИ: извлечение параметров дома из текста пользователя."""
import json
import re
import time
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.5-flash-lite"
# если у основной модели закончился лимит или она недоступна, пробуем запасные
# (у каждой модели свой лимит запросов)
MODELS = [MODEL, "gemini-3.8-flash", "gemini-3.6-flash"]
BASE_DIR = Path(__file__).parent
PROMPT_DIRS = [BASE_DIR / "prompts", BASE_DIR / "data" / "prompts"]


class LLMError(Exception):
    """Понятная ошибка для пользователя (без трассировки)."""


def _problem(e: Exception) -> str:
    """Короткая понятная причина сбоя запроса к ИИ."""
    code = getattr(e, "code", None)
    text = str(e)
    low = text.lower()
    if code == 429 or "resource_exhausted" in low or "quota" in low:
        return "превышен лимит запросов к ИИ, подождите 1–2 минуты"
    if code in (401, 403) or "api key" in low or "api_key" in low or "permission" in low:
        return "ключ API не принят"
    if code == 404 or "not found" in low:
        return "модель не найдена"
    if code in (500, 502, 503, 504) or "unavailable" in low or "overloaded" in low:
        return "сервис Google временно перегружен"
    if "timeout" in low or "timed out" in low:
        return "истекло время ожидания ответа"
    return f"{type(e).__name__}" + (f", код {code}" if code else "")


def _load_prompt(name: str) -> str:
    """Читает промпт из prompts/ (или data/prompts/)."""
    for folder in PROMPT_DIRS:
        path = folder / name
        if path.exists():
            return path.read_text(encoding="utf-8")
    raise LLMError(f"Не найден файл промпта prompts/{name}.")


def _client(timeout_ms: int):
    try:
        api_key = st.secrets["API_KEY"]
    except Exception:
        raise LLMError("Не найден ключ API. Добавьте API_KEY в Secrets приложения.")
    try:
        return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_ms))
    except Exception:
        return genai.Client(api_key=api_key)


def _generate(client, contents, config):
    """Запрос к модели с переходом на запасные модели при сбое."""
    last = None
    for model in MODELS:
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except Exception as e:
            last = e
            if getattr(e, "code", None) in (401, 403):  # ключ не принят: другая модель не поможет
                break
    raise last


def _no_retry(e: Exception) -> bool:
    """Лимит или неверный ключ: повтор запроса не поможет, а лишь тратит лимит."""
    return getattr(e, "code", None) in (401, 403, 429) or "resource_exhausted" in str(e).lower()


def _clean(raw: str) -> str:
    """Убирает ```json ... ``` и всё лишнее вокруг JSON."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        text = text[start:end + 1]
    return text


def _number(value):
    """Приводит значение к числу или None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[^\d.,]", "", str(value)).replace(",", ".")
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def _normalize(data: dict) -> dict:
    area = _number(data.get("area"))
    floors = _number(data.get("floors"))
    budget = _number(data.get("budget_kzt"))
    city = data.get("city")
    wishes = data.get("wishes")
    return {
        "area": area if area and area > 0 else None,
        "floors": int(floors) if floors and floors >= 1 else None,
        "city": str(city).strip() if city else None,
        "budget_kzt": budget if budget and budget > 0 else None,
        "wishes": str(wishes).strip() if wishes else "",
    }


def extract_params(text: str) -> dict:
    """Параметры дома из текста. Одинаковые описания не отправляются в ИИ повторно."""
    return _extract_cached(text.strip())


@st.cache_data(show_spinner=False, ttl=3600, max_entries=200)
def _extract_cached(text: str) -> dict:
    """Отправляет описание дома модели и возвращает словарь параметров.

    Ключи: area, floors, city, budget_kzt, wishes (null -> None).
    При сбое повторяет запрос один раз, затем бросает LLMError.
    """
    system_prompt = _load_prompt("extract.txt")
    client = _client(30_000)
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
    )

    last_problem = "сбой"
    for _ in range(2):  # одна попытка + один повтор
        try:
            response = _generate(client, text, config)
            raw = response.text or ""
        except Exception as e:
            last_problem = _problem(e)
            if _no_retry(e):
                break  # повтор только тратит лимит
            time.sleep(2)
            continue
        try:
            data = json.loads(_clean(raw))
            if not isinstance(data, dict):
                raise ValueError
            return _normalize(data)
        except ValueError:
            last_problem = "ИИ вернул ответ в неверном формате"

    raise LLMError(
        f"Не удалось разобрать описание ({last_problem}). "
        "Попробуйте ещё раз или заполните параметры вручную."
    )


# ---------- объяснение и план действий ----------
def _mln(x) -> str:
    return f"{x / 1_000_000:.1f}".replace(".", ",") + " млн ₸"


def _budget_status(budget, lo, hi, pack_lo, pack_hi) -> dict:
    """Сравнение бюджета с расчётом делает код, а не модель."""
    if budget < lo:
        smeta = f"бюджет ниже минимальной сметы ({_mln(lo)}): даже учтённая часть не укладывается"
    elif budget <= hi:
        smeta = f"бюджет внутри диапазона сметы ({_mln(lo)} — {_mln(hi)}): граница пересекает бюджет"
    else:
        smeta = f"бюджет выше максимальной сметы ({_mln(hi)}) по учтённым позициям"
    result = {"смета": smeta}
    if pack_lo:
        if budget < pack_lo:
            result["под_ключ"] = f"бюджет ниже цены «под ключ» у подрядчиков (от {_mln(pack_lo)})"
        elif pack_hi and budget < pack_hi:
            result["под_ключ"] = f"бюджет внутри диапазона цены «под ключ» ({_mln(pack_lo)} — {_mln(pack_hi)})"
        else:
            result["под_ключ"] = "бюджет не ниже цены «под ключ» у подрядчиков"
    return result


def build_explain_payload(params: dict, totals, table, tech_info: list, price_date: str) -> dict:
    """Собирает данные для модели: параметры дома, расчёт программы, характеристики технологий."""
    budget = float(params["budget_tg"])
    results = []
    for _, t in totals.iterrows():
        sub = table[table["технология"] == t["технология"]]
        stages = {
            str(stage): {"от_тг": int(round(g["от, ₸"].sum())), "до_тг": int(round(g["до, ₸"].sum()))}
            for stage, g in sub.groupby("этап", sort=False)
        }
        pack_lo = t["пакет от, ₸"] if t["пакет от, ₸"] == t["пакет от, ₸"] else None  # NaN -> None
        pack_hi = t["пакет до, ₸"] if t["пакет до, ₸"] == t["пакет до, ₸"] else None
        item = {
            "технология": t["технология"],
            "смета_от_тг": int(round(t["от, ₸"])),
            "смета_до_тг": int(round(t["до, ₸"])),
            "по_этапам": stages,
            "позиций_всего": int(t["позиций"]),
            "позиций_с_полной_ценой": int(t["с ценой"]),
            "позиций_с_частичной_ставкой": int(t["частично"]),
            "позиций_без_цены": int(t["без цены"]),
            "сравнение_с_бюджетом": _budget_status(budget, t["от, ₸"], t["до, ₸"], pack_lo, pack_hi),
        }
        if pack_lo:
            item["дом_под_ключ_у_подрядчиков_от_тг"] = int(round(pack_lo))
            item["дом_под_ключ_у_подрядчиков_до_тг"] = int(round(pack_hi or pack_lo))
        results.append(item)

    return {
        "параметры_дома": {
            "площадь_м2": params["area"],
            "этажей": params["floors"],
            "город": params["city"],
            "бюджет_тг": int(round(budget)),
            "пожелания": params.get("wishes") or "не указаны",
            "желаемый_срок": params.get("deadline") or "не указан",
        },
        "дата_цен": price_date,
        "результаты_расчёта": results,
        "оговорки_к_расчёту": [
            "Смета предварительная и неполная: у части позиций в базе только частичная ставка "
            "(например, отдельная работа без материалов) или нет цены, поэтому реальная стоимость может быть выше.",
            "Объёмы многих позиций взяты из учебной ведомости дома 100 м² в один этаж и пересчитаны на параметры "
            "пользователя по допущениям программы.",
            "Цена «под ключ» у подрядчиков показана как независимый ориентир, а не как сумма сметы.",
        ],
        "характеристики_технологий": tech_info,
    }


def explain(params: dict, totals, table, tech_info: list, price_date: str) -> str:
    """Объяснение выбора технологии и план действий от модели (prompts/explain.txt)."""
    system_prompt = _load_prompt("explain.txt")
    payload = build_explain_payload(params, totals, table, tech_info, price_date)
    contents = "Данные для анализа (JSON):\n" + json.dumps(payload, ensure_ascii=False, indent=1)
    return _explain_cached(system_prompt, contents)


@st.cache_data(show_spinner=False, ttl=3600, max_entries=100)
def _explain_cached(system_prompt: str, contents: str) -> str:
    client = _client(60_000)
    config = types.GenerateContentConfig(system_instruction=system_prompt)
    last_problem = "пустой ответ"
    for _ in range(2):  # одна попытка + один повтор
        try:
            response = _generate(client, contents, config)
            text = (response.text or "").strip()
            if text:
                return text
        except Exception as e:
            last_problem = _problem(e)
            if _no_retry(e):
                break
            time.sleep(2)
    raise LLMError(
        f"Не удалось подготовить рекомендацию ({last_problem}). "
        "Нажмите «Рассчитать» ещё раз через минуту."
    )
