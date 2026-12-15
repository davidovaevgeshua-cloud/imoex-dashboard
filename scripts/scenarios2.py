"""
Сценарный анализ по модели: Urals FOB в долларах, USD/RUB и ОФЗ 5 лет с отдельными коэффициентами.
Для нефти берётся полусумма текущей средней за 63 сессии и цены сценария; курс и ставка — значения сценария.
"""
import json
import os

import numpy as np
import pandas as pd

WORKDIR = os.environ.get("WORKDIR", "/home/user/workspace")

with open(f"{WORKDIR}/model_results.json") as f:
    res = json.load(f)

coef = {k: v["value"] for k, v in res["model"]["coefficients"].items()}
fv = res["fair_value_now"]
IMOEX_NOW = fv["imoex_actual"]
URALS_NOW = fv["inputs"]["urals"]
URALS_MA3M_NOW = fv["inputs"]["urals_ma3m"]
USDRUB_NOW = fv["inputs"]["usdrub"]
OFZ_NOW = fv["inputs"]["ofz5y"]
DEV_NOW = fv["deviation_pct"] / 100
GAMMA = max(0.0, -res["ecm"]["gamma_ect"])


def fair(urals, usdrub, ofz):
    oil = (URALS_MA3M_NOW + urals) / 2
    return np.exp(coef["const"] + coef["log_urals_ma3m"] * np.log(oil)
                  + coef["log_usdrub"] * np.log(usdrub) + coef["ofz5y"] * ofz)


def project(urals, usdrub, ofz, days, mode="ecm"):
    remaining = {"ecm": np.exp(-GAMMA * days), "full": 0.0, "none": 1.0}[mode]
    fair_end = fair(urals, usdrub, ofz)
    return fair_end * (1 + DEV_NOW * remaining), fair_end


# Urals values are provisional: the former Brent presets (55/68/80) times the average Urals/Brent ratio
# over the 63 sessions to 15.12.2026 (0.788), rounded. Replace with the owner's Urals assumptions.
# Sell-side macro forecast (tables "Базовый сценарий" and "Оптимистичный/Пессимистичный сценарий РФ",
# market data as of 30.11.2026). Values: Urals $/bbl, USD/RUB, nominal OFZ 10Y yield %.
REPORT = {
    "1К27": {"Пессимистичный": (45, 95, 18.0), "Базовый": (65, 85, 16.5), "Оптимистичный": (50, 80, 15.5)},
    "2027": {"Пессимистичный": (40, 105, 18.5), "Базовый": (60, 90, 15.5), "Оптимистичный": (50, 90, 12.5)},
    "2028": {"Базовый": (52, 100, 13.7)},
}
# Nearest report column for each dashboard horizon (months). A scenario missing in a column uses the previous one.
HORIZON_COLUMN = {1: "1К27", 3: "1К27", 6: "1К27", 12: "2027", 24: "2028"}
NAMES = ["Пессимистичный", "Базовый", "Оптимистичный"]
# Fallback 10Y-5Y spread: report OFZ 10Y on 30.11.2026 (16.93%) minus MOEX curve 5Y on that date (16.24%).
SPREAD_FALLBACK = (0.69, "2026-11-30", "отчёт: ОФЗ 10 лет 16,93% на 30.11.2026 − КБД 5 лет 16,24%")


def spread_10y_5y():
    """Current spread between the 10Y and 5Y points of the MOEX zero-coupon curve, mean of the last 5 dates."""
    try:
        long = pd.read_csv(f"{WORKDIR}/ofz10y_cache.csv").set_index("date").ofz10y
        short = pd.read_csv(f"{WORKDIR}/ofz5y_cache.csv").set_index("date").ofz5y
        both = (long - short).dropna().sort_index().tail(5)
        if len(both):
            return float(both.mean()), both.index[-1], f"КБД Мосбиржи, среднее за {len(both)} дн."
    except FileNotFoundError:
        pass
    return SPREAD_FALLBACK


SPREAD, SPREAD_DATE, SPREAD_SOURCE = spread_10y_5y()


def preset_rows(months):
    column = HORIZON_COLUMN[months]
    order = list(REPORT)
    rows = []
    for name in NAMES:
        col = next(c for c in reversed(order[:order.index(column) + 1]) if name in REPORT[c])
        urals, usd, ofz10 = REPORT[col][name]
        rows.append({"name": name, "urals": urals, "usdrub": usd, "ofz10y": ofz10,
                     "ofz5y": round(ofz10 - SPREAD, 2), "column": col})
    rows.append({"name": "Статус-кво", "urals": URALS_NOW, "usdrub": USDRUB_NOW, "ofz10y": None,
                 "ofz5y": OFZ_NOW, "column": "текущие значения"})
    return rows


weights = {"Пессимистичный": 0.20, "Базовый": 0.50, "Оптимистичный": 0.20, "Статус-кво": 0.10}
presets = {str(h): preset_rows(h) for h in HORIZON_COLUMN}

print(f"IMOEX {IMOEX_NOW:,.0f}, fair value {fv['fair_value']:,.0f}, отклонение {DEV_NOW*100:+.1f}%")
print(f"Спред ОФЗ 10 лет − 5 лет: {SPREAD:+.2f} п.п. ({SPREAD_SOURCE}, {SPREAD_DATE})")
results = []
for h in [3, 6, 12]:
    print(f"\n--- {h}М ---")
    for row in presets[str(h)]:
        vals = {mode: (project(row["urals"], row["usdrub"], row["ofz5y"], 21*h, mode)[0] / IMOEX_NOW - 1) * 100
                for mode in ["ecm", "full"]}
        print(f"{row['name']:<16} {row['column']:<17} ECM {vals['ecm']:+6.1f}%   полное закрытие {vals['full']:+6.1f}%")
        if h == 6:
            results.append({**row, **{f"return_6m_{k}": round(v, 2) for k, v in vals.items()}})

ofz_carry_6m = ((1 + OFZ_NOW/100)**0.5 - 1) * 100
print("\nВзвешенная доходность 6М (ECM):", round(sum(weights[r["name"]] * r["return_6m_ecm"] for r in results), 2))

with open(f"{WORKDIR}/scenario_results.json", "w", encoding="utf-8") as f:
    json.dump({
        "starting": {"date": fv["date"], "imoex": IMOEX_NOW, "urals": URALS_NOW, "urals_ma3m": URALS_MA3M_NOW,
                     "usdrub": USDRUB_NOW, "ofz5y": OFZ_NOW, "fair": fv["fair_value"], "dev_pct": DEV_NOW*100},
        "reversion": {"gamma": GAMMA, "half_life_days": np.log(2)/GAMMA if GAMMA else None,
                      "reversion_3m": (1-np.exp(-GAMMA*63))*100, "reversion_6m": (1-np.exp(-GAMMA*126))*100,
                      "reversion_12m": (1-np.exp(-GAMMA*252))*100},
        "presets": presets, "spread": {"value": SPREAD, "date": SPREAD_DATE, "source": SPREAD_SOURCE},
        "scenarios_6m": results, "ofz_carry_6m_pct": ofz_carry_6m, "weights": weights,
    }, f, ensure_ascii=False, indent=2)
print("Сохранено: scenario_results.json")
