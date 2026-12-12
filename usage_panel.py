"""Замер токенов Gemini для раздела «Экономика» (только для разработчиков).

Включается параметром ?debug=1 в адресе сайта или флагом DEBUG_TOKENS = true в Secrets.
Обычные пользователи панель не видят, и для них ничего не меняется.
В режиме замера кэш ответов ИИ отключён: каждый запуск делает настоящие запросы.
"""
import streamlit as st

KINDS = [("extract", "1. Извлечение параметров"), ("explain", "2. Объяснение и план")]
_TRUE = ("1", "true", "yes", "on")


def debug_enabled() -> bool:
    try:
        value = st.query_params.get("debug")
    except Exception:
        try:
            value = (st.experimental_get_query_params().get("debug") or [None])[0]
        except Exception:
            value = None
    if str(value).strip().lower() in _TRUE:
        return True
    try:
        flag = st.secrets.get("DEBUG_TOKENS", False)
    except Exception:
        flag = False
    return str(flag).strip().lower() in _TRUE


# ---------- учёт ----------
def new_usage() -> dict:
    return {"model": "", "models": [], "prompt": 0, "output": 0, "thoughts": 0, "total": 0, "calls": 0}


def usage_from_response(response, model: str) -> dict:
    """Токены одного ответа модели (из response.usage_metadata) и имя модели, которая ответила."""
    meta = getattr(response, "usage_metadata", None)

    def field(name):
        value = getattr(meta, name, None) if meta is not None else None
        return int(value) if isinstance(value, (int, float)) else 0

    prompt, output, thoughts = field("prompt_token_count"), field("candidates_token_count"), field("thoughts_token_count")
    total = field("total_token_count") or (prompt + output + thoughts)
    return {"model": model, "prompt": prompt, "output": output, "thoughts": thoughts, "total": total}


def add_usage(acc: dict, one: dict) -> None:
    for key in ("prompt", "output", "thoughts", "total"):
        acc[key] += one[key]
    acc["calls"] += 1
    acc["model"] = one["model"]
    if one["model"] not in acc["models"]:
        acc["models"].append(one["model"])


def record_usage(kind: str, acc: dict) -> None:
    if not debug_enabled():
        return
    st.session_state.setdefault("usage", {})[kind] = acc
    _redraw()


def reset_usage() -> None:
    """Обнуляет счётчик (новый отчёт или кнопка «Начать заново»)."""
    st.session_state.pop("usage", None)
    _redraw()


# ---------- боковая панель ----------
def _n(x) -> str:
    return f"{int(x):,}".replace(",", " ")


def _line(u: dict) -> str:
    return (f"вход {_n(u['prompt'])} · выход {_n(u['output'])} · рассуждения {_n(u['thoughts'])} · "
            f"**всего {_n(u['total'])}**")


def _draw(slot) -> None:
    usage = st.session_state.get("usage", {})
    with slot.container():
        st.markdown("### Токены Gemini")
        st.caption("Только для разработчиков. Кэш ответов ИИ отключён.")
        total = new_usage()
        parts = []
        for kind, title in KINDS:
            u = usage.get(kind)
            st.markdown(f"**{title}**")
            if not u:
                st.markdown("— ещё не было запроса")
                continue
            st.markdown(f"модель: `{', '.join(u['models']) or '—'}` · вызовов: {u['calls']}")
            st.markdown(_line(u))
            for key in ("prompt", "output", "thoughts", "total", "calls"):
                total[key] += u[key]
            for m in u["models"]:
                if m not in total["models"]:
                    total["models"].append(m)
            parts.append(f"{title.split('. ', 1)[1].lower()}: вход {u['prompt']}, выход {u['output']}, всего {u['total']}")
        st.markdown("**Итого за отчёт**")
        if total["calls"]:
            st.markdown(_line(total))
            st.code("; ".join(parts) + f"; итого за отчёт: {total['total']} токенов "
                    f"(вход {total['prompt']}, выход {total['output']}, рассуждения {total['thoughts']}); "
                    f"модели: {', '.join(total['models'])}", language=None)
        else:
            st.markdown("— пока нет данных")


def _redraw() -> None:
    slot = st.session_state.get("_usage_slot")
    if slot is not None and debug_enabled():
        try:
            _draw(slot)
        except Exception:
            pass  # замер не должен ломать сайт


def render_usage_panel() -> None:
    """Вызывается один раз в начале app.py. Для обычных пользователей ничего не делает."""
    if not debug_enabled():
        return
    if "params" not in st.session_state:  # «Начать заново» или первый заход: счётчик с нуля
        st.session_state.pop("usage", None)
    slot = st.sidebar.empty()
    st.session_state["_usage_slot"] = slot
    _draw(slot)
