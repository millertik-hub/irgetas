"""Расчёт сметы по трём технологиям на основе data/prices.csv и data/norms.csv.

Допущения (их нужно проверить инженерам и записать в документ):
  * геометрия: площадь этажа = общая площадь / этажность; периметр = 4*sqrt(площадь этажа);
    площадь стен = периметр * ВЫСОТА_ЭТАЖА * этажность * (1 - ДОЛЯ_ПРОЁМОВ);
    площадь кровли = площадь этажа * КОЭФ_УКЛОНА;
  * позиции из учебной ведомости (project_qty) составлены для дома 100 м² в один этаж;
    для другого дома они масштабируются: по площади застройки (фундамент, земляные работы,
    кровля), по общей площади (остальное) или не масштабируются (разовые позиции).
"""
import csv
import io
import math
import re
from pathlib import Path

import pandas as pd

from fmt import money

DATA_DIR = Path(__file__).parent / "data"

# --- допущения геометрии (можно править) ---
FLOOR_HEIGHT = 3.0      # высота этажа, м
OPENINGS_SHARE = 0.15   # доля проёмов в стенах
ROOF_K = 1.2            # коэффициент уклона кровли
DEMO_AREA = 100.0       # площадь дома, для которого составлена учебная ведомость

TECHS = ["Газоблок", "Кирпич", "Каркас"]

# позиции, количество которых привязано к площади застройки (а не к общей площади)
FOOTPRINT_ITEMS = {
    "excavate", "soil_haul", "backfill", "base_bed", "foundation_concrete", "rebar",
    "foundation_labor", "form_hire", "waterproof_base", "roof_frame", "roof_extra",
    "roof_layers", "site_finish",
}
# разовые позиции: не зависят от размера дома
FIXED_ITEMS = {"survey", "site_setup", "pump", "doors_ext", "external_net", "commission"}

# единицы «м?» из-за кодировки потеряли степень: восстанавливаем по позиции
# штучные позиции и рейсы считаем целыми
INTEGER_ITEMS = {"windows", "doors_int", "doors_ext", "delivery", "waste"}

M3_ITEMS = {
    "aac_block_external", "foundation_concrete", "brick_mortar", "pine_50x150x6000",
    "pine_50x100x6000", "excavate", "soil_haul", "backfill", "base_bed", "foundation_labor",
}


class DataError(Exception):
    """Понятная ошибка данных для пользователя."""


# ---------- чтение «испорченных» CSV ----------
def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("cp1251", errors="replace")


def _read_csv(path: Path) -> pd.DataFrame:
    """Читает обычный CSV и CSV, пересохранённый Excel (строка целиком в кавычках, разделитель ;)."""
    if not path.exists():
        raise DataError(f"Не найден файл {path.name}.")
    text = _read_text(path)
    first = text.splitlines()[0] if text.strip() else ""
    rows = []
    if first.count(";") >= 1 and first.count(",") > first.count(";"):
        # формат после Excel: склеиваем ячейки обратно
        for cells in csv.reader(io.StringIO(text, newline=""), delimiter=";", quotechar='"'):
            while cells and cells[-1] == "":
                cells.pop()
            if cells:
                rows.append(next(csv.reader([";".join(cells)], delimiter=",", quotechar='"')))
    else:
        rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=","))
    if not rows:
        raise DataError(f"Файл {path.name} пустой.")
    header, body = rows[0], rows[1:]
    body = [r + [""] * (len(header) - len(r)) for r in body if len(r) >= 3]
    body = [r[: len(header)] for r in body]
    return pd.DataFrame(body, columns=[h.strip() for h in header])


def _num(value):
    if value is None:
        return None
    s = str(value).strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _clean_name(name: str) -> str:
    name = re.sub(r"(?<=\d)\?(?=\d)", "×", name)
    name = name.replace("кг/м?", "кг/м³").replace("м?", "м²")
    return name.strip()


def _unit(item_id: str, unit: str) -> str:
    if unit == "м?":
        return "м³" if item_id in M3_ITEMS else "м²"
    return unit


def load_data():
    prices = _read_csv(DATA_DIR / "prices.csv")
    norms = _read_csv(DATA_DIR / "norms.csv")
    for col in ("item_id", "price_kzt", "supplier", "source_url", "date", "offer_status", "applicable_technology"):
        if col not in prices.columns:
            raise DataError(f"В prices.csv нет колонки {col}.")
    for col in ("technology", "stage", "item_id", "quantity_mode", "included"):
        if col not in norms.columns:
            raise DataError(f"В norms.csv нет колонки {col}.")
    prices["price"] = prices["price_kzt"].map(_num)
    prices["upper"] = prices.get("published_upper_kzt", pd.Series([""] * len(prices))).map(_num)
    return prices, norms


# ---------- геометрия ----------
def geometry(area: float, floors: int) -> dict:
    floor_area = area / floors
    perimeter = 4 * math.sqrt(floor_area)
    wall_area = perimeter * FLOOR_HEIGHT * floors * (1 - OPENINGS_SHARE)
    roof_area = floor_area * ROOF_K
    return {
        "floor_area": area,          # общая площадь (полы, потолки)
        "footprint": floor_area,     # площадь застройки
        "perimeter": perimeter,
        "wall_area": wall_area,
        "roof_area": roof_area,
    }


def _scale(item_id: str, area: float, floors: int) -> float:
    if item_id in FIXED_ITEMS:
        return 1.0
    if item_id in FOOTPRINT_ITEMS:
        return (area / floors) / DEMO_AREA
    return area / DEMO_AREA


def _purchased(raw: float, waste_pct: float, step, minimum):
    qty = raw * (1 + (waste_pct or 0) / 100.0)
    if step:
        qty = math.ceil(qty / step - 1e-9) * step
    if minimum:
        qty = max(qty, minimum)
    return qty


def _price_range(rows: pd.DataFrame):
    """Минимальная и максимальная цена среди поставщиков (с учётом опубликованной верхней границы)."""
    priced = rows[rows["price"].notna()]
    if priced.empty:
        return None
    low = priced["price"].min()
    high = max(priced["price"].max(), priced["upper"].max() if priced["upper"].notna().any() else 0)
    suppliers = "; ".join(dict.fromkeys(priced["supplier"].tolist()))
    links = " | ".join(dict.fromkeys(priced["source_url"].tolist()))
    statuses = set(priced["offer_status"])
    dates = priced["date"].dropna().tolist()
    return {
        "low": low, "high": high, "suppliers": suppliers, "links": links,
        "partial": statuses <= {"component_only"},
        "kind": ", ".join(sorted(statuses)),
        "date": max(dates) if dates else "",
        "name": priced["name"].iloc[0],
        "unit": priced["unit"].iloc[0],
    }


def calculate(params: dict):
    """params: area (м²), floors (int). Возвращает (строки сметы, итоги по технологиям, дата цен)."""
    area = float(params["area"])
    floors = int(params["floors"])
    prices, norms = load_data()
    geo = geometry(area, floors)
    wanted = params.get("technologies") or TECHS

    lines = []
    for _, n in norms.iterrows():
        tech = n["technology"]
        if tech not in wanted or str(n["included"]).strip().lower() != "yes":
            continue
        item = n["item_id"]
        mode = n["quantity_mode"]
        if mode == "geometry":
            base = geo.get(n["basis"])
            qpu = _num(n.get("qty_per_unit"))
            if base is None or qpu is None:
                continue
            raw = base * qpu
        else:
            pq = _num(n.get("project_qty"))
            if pq is None:
                continue
            raw = pq * _scale(item, area, floors)
        qty = _purchased(raw, _num(n.get("waste_pct")), _num(n.get("purchase_step")), _num(n.get("minimum_order")))
        if item in INTEGER_ITEMS:
            qty = math.ceil(qty - 1e-9)

        cand = prices[
            (prices["item_id"] == item)
            & prices["applicable_technology"].map(lambda v: "Все" in v.split("|") or tech in v.split("|"))
            & (prices["offer_status"] != "package_only")
        ]
        pr = _price_range(cand)
        base_line = {
            "технология": tech,
            "этап": n["stage"],
            "item_id": item,
            "позиция": _clean_name(n["name"]),
            "ед.": _unit(item, n["unit"]),
            "кол-во": round(qty, 2),
        }
        if pr is None:
            lines.append({**base_line, "цена от": None, "цена до": None, "от, ₸": 0.0, "до, ₸": 0.0,
                          "статус": "нет цены — нужен запрос", "поставщик": "", "источник": ""})
        else:
            status = "частичная ставка" if (pr["partial"] or n.get("price_status") == "частичная ставка") else "цена есть"
            lines.append({**base_line, "цена от": pr["low"], "цена до": pr["high"],
                          "от, ₸": qty * pr["low"], "до, ₸": qty * pr["high"],
                          "статус": status, "поставщик": pr["suppliers"], "источник": pr["links"]})
    table = pd.DataFrame(lines)
    if table.empty:
        raise DataError("По выбранным технологиям нет данных в norms.csv.")

    # ориентир: пакетное предложение подрядчика «дом под ключ»
    pk = prices[prices["offer_status"] == "package_only"]
    totals = []
    for tech in wanted:
        t = table[table["технология"] == tech]
        if t.empty:
            continue
        pack = pk[pk["applicable_technology"].map(lambda v: tech in v.split("|"))]
        pack_low = pack["price"].min() * area if not pack.empty else None
        pack_high = pack["price"].max() * area if not pack.empty else None
        totals.append({
            "технология": tech,
            "от, ₸": t["от, ₸"].sum(),
            "до, ₸": t["до, ₸"].sum(),
            "позиций": len(t),
            "с ценой": int((t["статус"] == "цена есть").sum()),
            "частично": int((t["статус"] == "частичная ставка").sum()),
            "без цены": int((t["статус"].str.startswith("нет цены")).sum()),
            "пакет от, ₸": pack_low,
            "пакет до, ₸": pack_high,
        })
    price_date = max(prices["date"].replace("", pd.NA).dropna()) if prices["date"].replace("", pd.NA).notna().any() else ""
    return table, pd.DataFrame(totals), price_date


# ---------- характеристики технологий (data/tech.csv) ----------
_TECH_FIELDS = [
    "technology", "heat", "duration", "seismic", "pros", "cons", "scope", "comparison_limit",
    "seismic_edition", "source_checked", "site_inputs", "wall_inputs", "engineering_inputs",
]


def _fix_text(text: str) -> str:
    """Восстанавливает символы, потерянные при сохранении в cp1251 (², ³, λ, ≈)."""
    t = str(text)
    t = t.replace("кг/м?", "кг/м³").replace("м?·К", "м²·К").replace("м?", "м²")
    t = re.sub(r"R\?(?=\d)", "R≈", t)
    t = re.sub(r"\?(?=\s*=)", "λ", t)
    t = re.sub(r"(?:(?<=^)|(?<=[\s:(]))\?(?=\s*(?:блока|кладки))", "λ", t)
    return t.strip()


def load_tech_info(technologies=None) -> list:
    """Характеристики технологий из tech.csv (без ссылок), с исправленными символами."""
    df = _read_csv(DATA_DIR / "tech.csv")
    out = []
    for _, row in df.iterrows():
        if technologies and row["technology"] not in technologies:
            continue
        out.append({f: _fix_text(row[f]) for f in _TECH_FIELDS if f in df.columns and str(row[f]).strip()})
    return out


# ---------- предложения «под ключ», бюджет, сравнение по этапам, ссылки ----------
def package_offers(area: float, technologies=None) -> pd.DataFrame:
    """Предложения подрядчиков «дом под ключ»: цена за м² и итог для площади пользователя."""
    prices, _ = load_data()
    pk = prices[(prices["offer_status"] == "package_only") & prices["price"].notna()]
    rows, seen = [], set()
    for _, r in pk.iterrows():
        for tech in r["applicable_technology"].split("|"):
            if tech not in TECHS or (technologies and tech not in technologies):
                continue
            if (tech, r["supplier"]) in seen:
                continue
            seen.add((tech, r["supplier"]))
            rows.append({
                "технология": tech,
                "поставщик": r["supplier"],
                "цена за м²": r["price"],
                "итого": r["price"] * float(area),
                "от": str(r.get("rate_type", "")).strip().lower() == "от",
                "источник": r["source_url"],
            })
    return pd.DataFrame(rows, columns=["технология", "поставщик", "цена за м²", "итого", "от", "источник"])


def _offer_text(o: dict) -> str:
    prefix = "от " if o["от"] else ""
    if o["разница"] >= 0:
        return f"{o['поставщик']}: {prefix}{money(o['итого'])} — хватает, запас {money(o['разница'])}"
    return f"{o['поставщик']}: {prefix}{money(o['итого'])} — не хватает {money(-o['разница'])}"


def budget_verdicts(budget_tg: float, totals: pd.DataFrame, offers: pd.DataFrame) -> dict:
    """Единый расчёт «хватает ли бюджета»: для карточек, рекомендации ИИ и PDF.

    Возвращает {"по_технологиям": {технология: {"смета": {...}, "под_ключ": {...}}}, "общий_вывод": str}.
    """
    budget_tg = float(budget_tg)
    per_tech = {}
    for _, t in totals.iterrows():
        tech, lo, hi = t["технология"], float(t["от, ₸"]), float(t["до, ₸"])
        if budget_tg < lo:
            sm = {"статус": "не_хватает", "разница": budget_tg - lo,
                  "текст": f"даже учтённая часть не укладывается: до нижней границы сметы ({money(lo)}) не хватает {money(lo - budget_tg)}"}
        elif budget_tg <= hi:
            sm = {"статус": "внутри_диапазона", "разница": 0.0,
                  "текст": f"бюджет внутри диапазона сметы ({money(lo)} — {money(hi)}): граница пересекает бюджет"}
        else:
            sm = {"статус": "хватает", "разница": budget_tg - hi,
                  "текст": f"по учтённым позициям укладывается: запас до верхней границы сметы ({money(hi)}) составляет {money(budget_tg - hi)}"}

        items = []
        for _, o in offers[offers["технология"] == tech].iterrows():
            d = {"поставщик": o["поставщик"], "итого": float(o["итого"]), "от": bool(o["от"]),
                 "источник": o["источник"], "разница": budget_tg - float(o["итого"])}
            d["текст"] = _offer_text(d)
            items.append(d)
        n_ok = sum(1 for i in items if i["разница"] >= 0)
        if not items:
            pk = {"статус": "нет_предложений", "текст": "предложений «под ключ» в базе нет"}
        else:
            status = "хватает" if n_ok == len(items) else ("не_хватает" if n_ok == 0 else "частично")
            pk = {"статус": status, "текст": "; ".join(i["текст"] for i in items)}
        pk["предложения"] = items
        per_tech[tech] = {"смета": sm, "под_ключ": pk}

    # общий вывод
    ok = [t for t, v in per_tech.items() if v["смета"]["статус"] == "хватает"]
    inside = [t for t, v in per_tech.items() if v["смета"]["статус"] == "внутри_диапазона"]
    bad = [t for t, v in per_tech.items() if v["смета"]["статус"] == "не_хватает"]
    if len(ok) == len(per_tech):
        part1 = "По учтённым позициям все технологии укладываются в бюджет."
    else:
        bits = []
        if ok:
            bits.append("укладываются: " + ", ".join(ok))
        if inside:
            bits.append("бюджет внутри диапазона сметы: " + ", ".join(inside))
        if bad:
            bits.append("не укладываются: " + ", ".join(bad))
        part1 = "По учтённым позициям " + "; ".join(bits) + "."

    all_offers = [(t, i) for t, v in per_tech.items() for i in v["под_ключ"]["предложения"]]
    part2 = ""
    if all_offers:
        affordable = [(t, i) for t, i in all_offers if i["разница"] >= 0]
        beyond = [(t, i) for t, i in all_offers if i["разница"] < 0]
        def label(t, i):
            return f"{t}, {i['поставщик']}: {'от ' if i['от'] else ''}{money(i['итого'])}"
        if not affordable:
            t, i = min(beyond, key=lambda x: x[1]["итого"])
            part2 = (f"Все показанные предложения «под ключ» дороже бюджета ({money(budget_tg)}). "
                     f"Ближайшее: {label(t, i)}. До этой цены не хватает {money(-i['разница'])}.")
        elif not beyond:
            part2 = "Бюджета хватает на все показанные предложения «под ключ»."
        else:
            t1, i1 = min(affordable, key=lambda x: x[1]["итого"])
            t2, i2 = min(beyond, key=lambda x: x[1]["итого"])
            part2 = (f"Бюджета хватает на {len(affordable)} из {len(all_offers)} показанных предложений «под ключ». "
                     f"Самое дешёвое: {label(t1, i1)}. Ближайшее, на которое не хватает: {label(t2, i2)}, не хватает {money(-i2['разница'])}.")
    return {"по_технологиям": per_tech, "общий_вывод": (part1 + " " + part2).strip()}


def stage_comparison(table: pd.DataFrame) -> pd.DataFrame:
    """Одна таблица: строки — этапы, столбцы — технологии (диапазон или одна сумма)."""
    from fmt import money_range
    techs = list(dict.fromkeys(table["технология"]))
    order = ["изыскания и подготовка", "земляные работы", "фундамент", "стены и перегородки",
             "перекрытия и полы", "кровля", "окна и двери", "фасад", "инженерные сети",
             "внутренняя отделка", "наружные работы", "логистика и завершение"]
    found = list(dict.fromkeys(table["этап"]))
    stages = [s for s in order if s in found] + [s for s in found if s not in order]
    rows = []
    for stage in stages:
        row = {"Этап": stage[:1].upper() + stage[1:]}
        for tech in techs:
            sub = table[(table["технология"] == tech) & (table["этап"] == stage)]
            row[tech] = money_range(sub["от, ₸"].sum(), sub["до, ₸"].sum()) if not sub.empty else "—"
        rows.append(row)
    total = {"Этап": "Итого по учтённым позициям"}
    for tech in techs:
        sub = table[table["технология"] == tech]
        total[tech] = money_range(sub["от, ₸"].sum(), sub["до, ₸"].sum())
    rows.append(total)
    return pd.DataFrame(rows)


def _link_label(cost_type: str, name: str) -> str:
    if "монтаж" in name.lower():
        return "Стоимость монтажа"
    return {"материал": "Карточка товара", "работа": "Стоимость работ", "услуга": "Стоимость услуги",
            "техника": "Стоимость аренды"}.get(cost_type, "Прайс поставщика")


def offers_for_items(item_ids, tech: str) -> dict:
    """Для каждой позиции: список предложений поставщиков с названием ссылки."""
    prices, _ = load_data()
    sub = prices[
        prices["item_id"].isin(set(item_ids))
        & prices["price"].notna()
        & (prices["offer_status"] != "package_only")
        & prices["applicable_technology"].map(lambda v: "Все" in v.split("|") or tech in v.split("|"))
    ]
    out = {}
    for _, r in sub.iterrows():
        out.setdefault(r["item_id"], []).append({
            "поставщик": r["supplier"],
            "цена": r["price"],
            "ссылка": r["source_url"],
            "название": _link_label(str(r.get("cost_type", "")), str(r["name"])),
        })
    return out
