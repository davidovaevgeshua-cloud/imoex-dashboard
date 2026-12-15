"""
Сценарный анализ по модели: Urals FOB в долларах, USD/RUB и ОФЗ 5 лет с отдельными коэффициентами.
Для нефти берётся полусумма текущей средней за 63 сессии и цены сценария; курс и ставка — значения сценария.
"""
import json
import os

import numpy as np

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
scenarios = [
    ("Пессимистичный", 43, 100, 17.0),
    ("Базовый",       54, 92,  14.0),
    ("Оптимистичный", 63, 85,  12.0),
    ("Статус-кво",    URALS_NOW, USDRUB_NOW, OFZ_NOW),
]
weights = {"Пессимистичный": 0.20, "Базовый": 0.50, "Оптимистичный": 0.20, "Статус-кво": 0.10}

print(f"IMOEX {IMOEX_NOW:,.0f}, fair value {fv['fair_value']:,.0f}, отклонение {DEV_NOW*100:+.1f}%")
results = []
for days, label in [(63, "3М"), (126, "6М"), (252, "12М")]:
    print(f"\n--- {label} ---")
    for name, br, usd, ofz in scenarios:
        vals = {mode: (project(br, usd, ofz, days, mode)[0] / IMOEX_NOW - 1) * 100 for mode in ["ecm", "full"]}
        print(f"{name:<16} ECM {vals['ecm']:+6.1f}%   полное закрытие {vals['full']:+6.1f}%")
        if days == 126:
            results.append({"name": name, "urals": br, "usdrub": usd, "ofz5y": ofz,
                            **{f"return_6m_{k}": round(v, 2) for k, v in vals.items()}})

ofz_carry_6m = ((1 + OFZ_NOW/100)**0.5 - 1) * 100
print("\nВзвешенная доходность 6М (ECM):", round(sum(weights[r["name"]] * r["return_6m_ecm"] for r in results), 2))

with open(f"{WORKDIR}/scenario_results.json", "w", encoding="utf-8") as f:
    json.dump({
        "starting": {"date": fv["date"], "imoex": IMOEX_NOW, "urals": URALS_NOW, "urals_ma3m": URALS_MA3M_NOW,
                     "usdrub": USDRUB_NOW, "ofz5y": OFZ_NOW, "fair": fv["fair_value"], "dev_pct": DEV_NOW*100},
        "reversion": {"gamma": GAMMA, "half_life_days": np.log(2)/GAMMA if GAMMA else None,
                      "reversion_3m": (1-np.exp(-GAMMA*63))*100, "reversion_6m": (1-np.exp(-GAMMA*126))*100,
                      "reversion_12m": (1-np.exp(-GAMMA*252))*100},
        "scenarios_6m": results, "ofz_carry_6m_pct": ofz_carry_6m, "weights": weights,
    }, f, ensure_ascii=False, indent=2)
print("Сохранено: scenario_results.json")
