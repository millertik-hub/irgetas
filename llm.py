"""Работа с ИИ: извлечение параметров дома из текста пользователя."""
import json
import re
import time
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types

from fmt import date_ru
from usage_panel import add_usage, debug_enabled, new_usage, record_usage, reset_usage, usage_from_response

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
    """Запрос к модели с переходом на запасные. Возвращает (ответ, имя модели, которая ответила)."""
    last = None
    for model in MODELS:
        try:
            return client.models.generate_content(model=model, contents=contents, config=config), model
        except Exception as e:
            last = e
            if getattr(e, "code", None) in (401, 403):  # ключ не принят: другая модель не поможет
                break
    raise last


def _no_retry(e: Exception) -> bool:
    """Лимит или неверный ключ: повтор запроса не поможет, а лишь тратит лимит."""
    return getattr(e, "code", None) in (401, 403, 429) or "resource_exhausted" in str(e).lower()


def _fill_missing(text: str, p: dict) -> dict:
    """Если модель вернула null, но параметр однозначно назван в тексте, берём его оттуда.

    Двусмысленные случаи (площадь «на этаже», диапазоны, участок, другая валюта,
    противоречия) не трогаем: их разбирает модель по правилам промпта.
    """
    t = text.lower().replace("ё", "е")
    out = dict(p)
    has_range = bool(re.search(r"\d\s*[–—-]\s*\d|\bот\s+\d+\s+до\s+\d+", t))

    if out["area"] is None:
        ambiguous = has_range or re.search(
            r"на\s+(?:каждом\s+)?этаж|кажд\w+\s+этаж|\bпо\s+\d+\s*(?:м|кв)|сотк|участ", t
        )
        m = re.search(r"(\d{2,4}(?:[.,]\d+)?)\s*(?:м\s*²|м\s*2|м\^2|кв\.?\s*м|квадрат\w*|кв\b)", t)
        if m and not ambiguous:
            out["area"] = float(m.group(1).replace(",", "."))

    if out["floors"] is None:
        found = set()
        words = {"одноэтажн": 1, "один этаж": 1, "двухэтажн": 2, "двух этажн": 2, "два этаж": 2,
                 "трехэтажн": 3, "трех этажн": 3, "три этаж": 3}
        for word, n in words.items():
            if word in t:
                found.add(n)
        for m in re.finditer(r"(\d)[\s-]*этаж", t):
            found.add(int(m.group(1)))
        if len(found) == 1:  # если два разных числа, это противоречие
            out["floors"] = found.pop()

    if out["budget_kzt"] is None and not has_range and not re.search(r"\$|долл|руб|евро|usd|eur|₽|€", t):
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:млн|миллион\w*)", t)
        if m:
            out["budget_kzt"] = float(m.group(1).replace(",", ".")) * 1_000_000
        else:
            m = re.search(r"(\d[\d\s]{5,}\d)\s*(?:тг|тенге|₸)", t)
            if m:
                out["budget_kzt"] = float(re.sub(r"\s", "", m.group(1)))

    if out["city"] is None and ("алматы" in t or "алма-ат" in t):
        out["city"] = "Алматы"
    return out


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
    area = _number(data.get("area_m2", data.get("area")))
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
    text = text.strip()
    if debug_enabled():  # режим замера токенов: настоящий запрос без кэша
        reset_usage()  # извлечение начинает новый отчёт: счётчик с нуля
        acc = new_usage()
        try:
            return _extract_call(text, acc)
        finally:
            record_usage("extract", acc)
    return _extract_cached(text)


@st.cache_data(show_spinner=False, ttl=3600, max_entries=200)
def _extract_cached(text: str) -> dict:
    return _extract_call(text, None)


def _extract_call(text: str, acc) -> dict:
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
            response, model = _generate(client, text, config)
            if acc is not None:
                add_usage(acc, usage_from_response(response, model))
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
            return _fill_missing(text, _normalize(data))
        except ValueError:
            last_problem = "ИИ вернул ответ в неверном формате"

    raise LLMError(
        f"Не удалось разобрать описание ({last_problem}). "
        "Попробуйте ещё раз или заполните параметры вручную."
    )


# ---------- объяснение и план действий ----------
def _tg(x) -> str:
    """12345678 -> '12 345 678 ₸'"""
    return f"{int(round(x)):,}".replace(",", " ") + " ₸"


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


def build_explain_payload(params: dict, totals, table, tech_info: list, price_date: str, verdicts=None) -> dict:
    """Собирает данные для модели: параметры дома, расчёт программы, характеристики технологий."""
    budget = float(params["budget_tg"])
    results = []
    for _, t in totals.iterrows():
        sub = table[table["технология"] == t["технология"]]
        stages = {
            str(stage): {"от": _tg(g["от, ₸"].sum()), "до": _tg(g["до, ₸"].sum())}
            for stage, g in sub.groupby("этап", sort=False)
        }
        pack_lo = t["пакет от, ₸"] if t["пакет от, ₸"] == t["пакет от, ₸"] else None  # NaN -> None
        pack_hi = t["пакет до, ₸"] if t["пакет до, ₸"] == t["пакет до, ₸"] else None
        item = {
            "технология": t["технология"],
            "смета_от": _tg(t["от, ₸"]),
            "смета_до": _tg(t["до, ₸"]),
            "по_этапам": stages,
            "позиций_всего": int(t["позиций"]),
            "позиций_с_полной_ценой": int(t["с ценой"]),
            "позиций_с_частичной_ставкой": int(t["частично"]),
            "позиций_без_цены": int(t["без цены"]),
            "сравнение_с_бюджетом": _budget_status(budget, t["от, ₸"], t["до, ₸"], pack_lo, pack_hi),
        }
        if verdicts:  # единый расчёт из calc.budget_verdicts: те же выводы, что в карточках и PDF
            vt = verdicts["по_технологиям"][t["технология"]]
            item["сравнение_с_бюджетом"] = {"смета": vt["смета"]["текст"], "под_ключ": vt["под_ключ"]["текст"]}
        if pack_lo:
            if pack_hi and round(pack_hi) != round(pack_lo):
                item["дом_под_ключ_у_подрядчиков"] = f"от {_tg(pack_lo)} до {_tg(pack_hi)}"
            else:
                item["дом_под_ключ_у_подрядчиков"] = f"{_tg(pack_lo)} (одно предложение)"
        results.append(item)

    return {
        "параметры_дома": {
            "площадь_м2": params["area"],
            "этажей": params["floors"],
            "город": params["city"],
            "бюджет": _tg(budget),
            "пожелания": params.get("wishes") or "не указаны",
            "желаемый_срок": params.get("deadline") or "не указан",
        },
        "дата_цен": date_ru(price_date),
        **({"общий_вывод_по_бюджету": verdicts["общий_вывод"]} if verdicts else {}),
        "результаты_расчёта": results,
        "оговорки_к_расчёту": [
            "Смета предварительная и неполная: у части позиций в базе только частичная ставка "
            "(например, отдельная работа без материалов) или нет цены, поэтому реальная стоимость может быть выше.",
            "Стены, полы и кровля считаются по геометрии дома пользователя. Остальные позиции (изыскания, земляные "
            "работы, фундамент, инженерные сети, отделка и др.) взяты из учебной ведомости дома 100 м² в один этаж "
            "и пересчитаны программой на площадь и этажность пользователя по допущениям, поэтому это приблизительно. "
            "Если в характеристиках технологий сказано, что эти позиции не пересчитаны, верно описание из этой оговорки.",
            "Цена «под ключ» у подрядчиков показана как независимый ориентир, а не как сумма сметы.",
        ],
        "характеристики_технологий": tech_info,
    }


def explain(params: dict, totals, table, tech_info: list, price_date: str, verdicts=None) -> str:
    """Объяснение выбора технологии и план действий от модели (prompts/explain.txt)."""
    system_prompt = _load_prompt("explain.txt")
    payload = build_explain_payload(params, totals, table, tech_info, price_date, verdicts)
    contents = "Данные для анализа (JSON):\n" + json.dumps(payload, ensure_ascii=False, indent=1)
    if debug_enabled():  # режим замера токенов: настоящий запрос без кэша
        acc = new_usage()
        try:
            return _explain_call(system_prompt, contents, acc)
        finally:
            record_usage("explain", acc)
    return _explain_cached(system_prompt, contents)


@st.cache_data(show_spinner=False, ttl=3600, max_entries=100)
def _explain_cached(system_prompt: str, contents: str) -> str:
    return _explain_call(system_prompt, contents, None)


def _explain_call(system_prompt: str, contents: str, acc) -> str:
    client = _client(60_000)
    config = types.GenerateContentConfig(system_instruction=system_prompt)
    last_problem = "пустой ответ"
    for _ in range(2):  # одна попытка + один повтор
        try:
            response, model = _generate(client, contents, config)
            if acc is not None:
                add_usage(acc, usage_from_response(response, model))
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
