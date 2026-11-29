"""Работа с ИИ: извлечение параметров дома из текста пользователя."""
import json
import re
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.8-flash"
BASE_DIR = Path(__file__).parent
PROMPT_PATHS = [
    BASE_DIR / "prompts" / "extract.txt",
    BASE_DIR / "data" / "prompts" / "extract.txt",
]


class LLMError(Exception):
    """Понятная ошибка для пользователя (без трассировки)."""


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
    """Отправляет описание дома модели и возвращает словарь параметров.

    Ключи: area, floors, city, budget_kzt, wishes (null -> None).
    При сбое повторяет запрос один раз, затем бросает LLMError.
    """
    system_prompt = None
    for path in PROMPT_PATHS:
        if path.exists():
            system_prompt = path.read_text(encoding="utf-8")
            break
    if system_prompt is None:
        raise LLMError("Не найден файл промпта prompts/extract.txt.")

    try:
        api_key = st.secrets["API_KEY"]
    except Exception:
        raise LLMError("Не найден ключ API. Добавьте API_KEY в Secrets приложения.")

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
    )

    last_problem = "сбой"
    for _ in range(2):  # одна попытка + один повтор
        try:
            response = client.models.generate_content(
                model=MODEL, contents=text, config=config
            )
            raw = response.text or ""
        except Exception:
            last_problem = "сервис ИИ недоступен"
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
