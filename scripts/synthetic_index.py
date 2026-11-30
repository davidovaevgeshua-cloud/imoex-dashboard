"""
Геополитический фактор для модели IMOEX.

Основной ряд: Polymarket, вероятность перемирия в течение 12 месяцев
(constant maturity, см. fetch_polymarket_cm.py) — один источник и одна шкала
на всей истории с 07.2023, без склейки с Kalshi.
Контроль: Kalshi KXZELENSKYPUTIN-29-VPUT, приведённый к 12-месячному
эквиваленту при постоянной интенсивности (k12).

Зависимость оценивается на НЕДЕЛЬНЫХ изменениях:
    Δlog IMOEX = a + b1·ΔОФЗ5Y + b2·Δlog(Brent в руб.) + b3·Δp12 + e,  HAC(4)
Уровни не используются: на уровнях корреляция ряда с IMOEX меняет знак
между подпериодами (ложная регрессия трендов).

Для сравнения считается прежняя версия (z-склейка Polymarket→Kalshi на 08.05.2026)
и вне выборки: обучение до 31.12.2025, проверка на 2026 году.

Выход:
  synthetic_index.csv         — дневной ряд (p_synthetic_raw = p12)
  synthetic_index_merged.csv  — недельная таблица для модели
  geo_decomposition.csv       — накопленное разложение доходности IMOEX
  model_extended.json         — коэффициенты и таблица сравнения
"""
import json
import os

import numpy as np
import pandas as pd
import statsmodels.api as sm

WORKDIR = os.environ.get("WORKDIR", "/home/user/workspace")
SPLICE = pd.Timestamp("2026-05-08")
START = pd.Timestamp("2023-07-13")
OOS_SPLIT = pd.Timestamp("2025-12-31")
DECOMP_START = pd.Timestamp("2025-01-01")
KALSHI_START = pd.Timestamp("2025-10-19")   # до этой даты сделок почти нет
KALSHI_END = pd.Timestamp("2029-01-20")

f = pd.read_csv(f"{WORKDIR}/imoex_factors.csv", parse_dates=["date"]).set_index("date")
cm = pd.read_csv(f"{WORKDIR}/polymarket_cm12.csv", parse_dates=["date"]).set_index("date")
k = pd.read_csv(f"{WORKDIR}/kalshi_KXZELENSKYPUTIN-29-VPUT.csv", parse_dates=["date"]).set_index("date")
poly_old = pd.read_csv(f"{WORKDIR}/polymarket_ceasefire_series.csv", parse_dates=["date"]).set_index("date")

# --- Kalshi → 12-месячный эквивалент
T = (KALSHI_END - k.index).days / 365.25
k["k12"] = 1 - np.exp(np.log(1 - k["p"].clip(upper=0.99)) / T)
k = k[k.index >= KALSHI_START]

# --- Прежняя версия: z-склейка (для сравнения)
po = poly_old.loc[poly_old.index <= SPLICE, "p"]
kp = k.loc[k.index > SPLICE, "p"]
k_all = pd.read_csv(f"{WORKDIR}/kalshi_KXZELENSKYPUTIN-29-VPUT.csv", parse_dates=["date"]).set_index("date")["p"]
z_old = pd.concat([(po - po.mean()) / po.std(), (kp - k_all.mean()) / k_all.std()])

# --- Дневной ряд
synth = pd.DataFrame({"p_synthetic_raw": cm["p12"], "n_mkts": cm["n_mkts"], "gen": cm["gen"]})
synth["source"] = "polymarket"
synth["p_synthetic_z"] = (synth["p_synthetic_raw"] - synth["p_synthetic_raw"].mean()) / synth["p_synthetic_raw"].std()
synth = synth.join(k["k12"], how="outer")
synth.index.name = "date"
synth.reset_index().to_csv(f"{WORKDIR}/synthetic_index.csv", index=False)

# --- Недельная таблица
d = f[["imoex", "ofz5y", "brent_rub", "usdrub"]].join(
    [synth["p_synthetic_raw"].rename("p12"), synth["k12"], z_old.rename("z_old")], how="left")
d[["p12", "k12", "z_old"]] = d[["p12", "k12", "z_old"]].ffill(limit=7)
d = d[d.index >= START].dropna(subset=["imoex", "ofz5y", "brent_rub"])
w = d.resample("W-FRI").last()
# метка недели = последняя фактическая дата торгов внутри недели
w.index = pd.DatetimeIndex(d["imoex"].resample("W-FRI").apply(lambda x: x.index.max()).values)
w = w[w.index.notna()]
w.index.name = "date"
w["r"] = np.log(w["imoex"]).diff()
w["dofz"] = w["ofz5y"].diff()
w["doil"] = np.log(w["brent_rub"]).diff()
for c in ["p12", "k12", "z_old"]:
    w["d_" + c] = w[c].diff()
w = w.iloc[1:]
w.reset_index().to_csv(f"{WORKDIR}/synthetic_index_merged.csv", index=False)

BASE = ["dofz", "doil"]


def fit(sub, x=None):
    cols = BASE + ([x] if x else [])
    s = sub.dropna(subset=["r"] + cols)
    base = sm.OLS(s["r"], sm.add_constant(s[BASE])).fit()
    if not x:
        return base, s, None
    m = sm.OLS(s["r"], sm.add_constant(s[cols])).fit(cov_type="HAC", cov_kwds={"maxlags": 4})
    return m, s, base


def oos(x):
    cols = BASE + ([x] if x else [])
    tr = w[w.index <= OOS_SPLIT].dropna(subset=["r"] + cols)
    te = w[w.index > OOS_SPLIT].dropna(subset=["r"] + cols)
    m = sm.OLS(tr["r"], sm.add_constant(tr[cols])).fit()
    pr = m.predict(sm.add_constant(te[cols], has_constant="add"))
    sse = ((te["r"] - pr) ** 2).sum()
    sst = ((te["r"] - te["r"].mean()) ** 2).sum()
    return 1 - sse / sst, len(te)


KWIN = w[w.index >= KALSHI_START].dropna(subset=["d_k12", "d_p12"])
rows = []
for key, label, x, sub in [
    ("base", "Без геофактора (ОФЗ + нефть)", None, w),
    ("z_old", "Прежняя: z-склейка Polymarket→Kalshi", "d_z_old", w),
    ("p12", "Новая: Polymarket, 12 мес. (constant maturity)", "d_p12", w),
    ("k12", "Контроль: Kalshi, 12 мес.-экв. (с 19.10.2025)", "d_k12", KWIN),
    ("p12_kwin", "Новая на окне Kalshi (с 19.10.2025)", "d_p12", KWIN),
]:
    m, s, base = fit(sub, x)
    r2_oos, n_oos = oos(x) if key in ("base", "z_old", "p12") else (None, None)
    rows.append({
        "key": key, "label": label,
        "n": int(m.nobs),
        "period": f"{s.index.min():%d.%m.%Y}–{s.index.max():%d.%m.%Y}",
        "corr": float(s["r"].corr(s[x])) if x else None,
        "beta": float(m.params[x]) if x else None,
        "t": float(m.tvalues[x]) if x else None,
        "r2": float(m.rsquared),
        "r2_base": float(base.rsquared) if base is not None else float(m.rsquared),
        "r2_oos_2026": float(r2_oos) if r2_oos is not None else None,
        "n_oos": n_oos,
    })
    if x:
        print(f"{label:<50} n={int(m.nobs):3} corr={rows[-1]['corr']:+.2f} t={rows[-1]['t']:+.2f} "
              f"R² {rows[-1]['r2_base']:.3f}→{rows[-1]['r2']:.3f}"
              + (f"  OOS-2026 R²={r2_oos:.3f}" if r2_oos is not None else ""))
    else:
        print(f"{label:<50} n={int(m.nobs):3} R²={m.rsquared:.3f}  OOS-2026 R²={r2_oos:.3f}")

# Стабильность по годам (новая версия)
by_year = []
for y in sorted(set(w.index.year)):
    sub = w[w.index.year == y]
    m, s, base = fit(sub, "d_p12")
    if m.nobs < 20:
        continue
    by_year.append({"year": int(y), "n": int(m.nobs), "corr": float(s["r"].corr(s["d_p12"])),
                    "beta": float(m.params["d_p12"]), "t": float(m.tvalues["d_p12"])})

# --- Итоговая модель и разложение
main_m, main_s, _ = fit(w, "d_p12")
p = main_m.params
dec = main_s[main_s.index >= DECOMP_START].copy()
dec["c_ofz"] = p["dofz"] * dec["dofz"]
dec["c_oil"] = p["doil"] * dec["doil"]
dec["c_geo"] = p["d_p12"] * dec["d_p12"]
dec["c_other"] = dec["r"] - dec["c_ofz"] - dec["c_oil"] - dec["c_geo"]
cum = dec[["r", "c_ofz", "c_oil", "c_geo", "c_other"]].cumsum()
cum = np.expm1(cum) * 100   # накопленный вклад, % (в лог-масштабе, переведён в %)
cum["p12"] = dec["p12"] * 100
cum.index.name = "date"
cum.reset_index().to_csv(f"{WORKDIR}/geo_decomposition.csv", index=False)

last = synth.dropna(subset=["p_synthetic_raw"]).iloc[-1]
last_k = synth.dropna(subset=["k12"]).iloc[-1]
p12_4w = w["p12"].iloc[-1] - w["p12"].iloc[-5]
out = {
    "spec": "Δlog IMOEX ~ ΔОФЗ5Y + Δlog(Brent, руб.) + Δp12, недельные данные, HAC(4)",
    "coefficients": {n: {"value": float(main_m.params[n]), "se": float(main_m.bse[n]),
                         "t": float(main_m.tvalues[n]), "p": float(main_m.pvalues[n])}
                     for n in main_m.params.index},
    "r_squared": float(main_m.rsquared), "n_obs": int(main_m.nobs),
    "effect_10pp_pct": float(np.expm1(p["d_p12"] * 0.10) * 100),
    "last_date": last.name.strftime("%d.%m.%Y"), "last_p12": float(last["p_synthetic_raw"]),
    "last_n_mkts": int(last["n_mkts"]),
    "last_k12": float(last_k["k12"]), "last_k12_date": last_k.name.strftime("%d.%m.%Y"),
    "p12_change_4w_pp": float(p12_4w * 100),
    "decomp_from": DECOMP_START.strftime("%d.%m.%Y"),
    "decomp_last": {c: float(cum[c].iloc[-1]) for c in ["r", "c_ofz", "c_oil", "c_geo", "c_other"]},
    "comparison": rows, "by_year": by_year,
}
with open(f"{WORKDIR}/model_extended.json", "w") as fh:
    json.dump(out, fh, indent=2, ensure_ascii=False)
print(f"\nβ(Δp12) = {p['d_p12']:+.3f} (t={main_m.tvalues['d_p12']:+.2f}); +10 п.п. → {out['effect_10pp_pct']:+.2f}% IMOEX")
print("Сохранено: synthetic_index.csv, synthetic_index_merged.csv, geo_decomposition.csv, model_extended.json")
