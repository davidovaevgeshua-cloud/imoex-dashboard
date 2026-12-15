"""
Эконометрическая модель IMOEX: Urals в долларах (средняя за 63 сессии), курс USD/RUB и ОФЗ 5 лет.

Urals: официальная месячная цена Минэкономразвития/Минфина до 2024 года, далее дневной FOB TankerMap.

  1. Регрессия на уровнях: ln(IMOEX) = c + b1*ln(Urals_ma3m) + b2*ln(USD/RUB) + b3*ОФЗ5,
     стандартные ошибки HAC (Newey-West). Нефть и курс имеют отдельные коэффициенты.
  2. Тест на коинтеграцию (Энгл–Грейнджер, p-value MacKinnon с поправкой на число факторов).
  3. Модель коррекции ошибок (ECM): Δln(IMOEX) на Δфакторы и лаг остатка — скорость возврата γ.
  4. Однодневная walk-forward проверка ECM против неизменной цены на последних 20% выборки.
  5. Fair value на каждую дату и отклонение индекса от него.
"""
import json
import os
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tsa.stattools import adfuller, coint

warnings.filterwarnings("ignore")
WORKDIR = os.environ.get("WORKDIR", "/home/user/workspace")
FACTORS = ["log_urals_ma3m", "log_usdrub", "ofz5y"]

df = pd.read_csv(f"{WORKDIR}/imoex_factors.csv", parse_dates=["date"]).sort_values("date")
df = df.dropna(subset=["imoex", "urals_ma3m", "brent_ma3m", "brent_rub_ma3m", "usdrub", "ofz5y"]).reset_index(drop=True)
df["log_imoex"] = np.log(df["imoex"])
df["log_urals_ma3m"] = np.log(df["urals_ma3m"])
df["log_usdrub"] = np.log(df["usdrub"])
results = {}


def coefficients(model):
    return {k: {"value": float(model.params[k]), "std_err_HAC": float(model.bse[k]),
                "t": float(model.tvalues[k]), "p": float(model.pvalues[k])} for k in model.params.index}


def adf(series):
    stat, p, *_ = adfuller(series.dropna(), autolag="AIC")
    return {"adf_stat": float(stat), "p_value": float(p)}


results["adf_tests"] = {k: adf(df[k]) for k in ["log_imoex", *FACTORS]}
results["adf_tests"].update({"d_" + k: adf(df[k].diff()) for k in ["log_imoex", *FACTORS]})

# ==================== 1. Уровни ====================
X = sm.add_constant(df[FACTORS])
y = df["log_imoex"]
# Residuals stay autocorrelated for about a year, so the HAC window covers 252 sessions.
model = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": 252})
results["model"] = {"n_obs": int(model.nobs), "r_squared": float(model.rsquared),
                    "adj_r_squared": float(model.rsquared_adj), "coefficients": coefficients(model)}

split = df["date"] >= "2022-02-24"
results["subperiods"] = {}
for label, mask in [("pre_2022", ~split), ("post_2022", split)]:
    m = sm.OLS(y[mask], X[mask]).fit()
    results["subperiods"][label] = {"n_obs": int(m.nobs), "r_squared": float(m.rsquared),
                                    "coefficients": {k: float(v) for k, v in m.params.items()}}

# ==================== 2. Коинтеграция ====================
stat, p_value, crit = coint(y, df[FACTORS])
results["cointegration"] = {"stat": float(stat), "p_value": float(p_value),
                            "crit_1_5_10": [float(c) for c in crit],
                            "note": "Энгл–Грейнджер, критические значения MacKinnon для трёх факторов"}

# ==================== 3. ECM ====================
resid = model.resid
ecm = pd.DataFrame({"d_log_imoex": y.diff(), "ect": resid.shift(1),
                    **{"d_" + k: df[k].diff() for k in FACTORS}}).dropna()
model_ecm = sm.OLS(ecm["d_log_imoex"], sm.add_constant(ecm.drop(columns="d_log_imoex"))).fit(
    cov_type="HAC", cov_kwds={"maxlags": 252})
gamma = float(model_ecm.params["ect"])
results["ecm"] = {"n_obs": int(model_ecm.nobs), "r_squared": float(model_ecm.rsquared),
                  "coefficients": coefficients(model_ecm), "gamma_ect": gamma,
                  "half_life_days": float(np.log(2) / -gamma) if gamma < 0 else None}

# ==================== 4. Однодневная walk-forward проверка ====================
x_all = X.to_numpy()
y_all = y.to_numpy()
n = len(df)
start = int(n * 0.8)
pred, naive, actual, dates = [], [], [], []
for t in range(start, n - 1):
    beta = np.linalg.lstsq(x_all[:t + 1], y_all[:t + 1], rcond=None)[0]
    res = y_all[:t + 1] - x_all[:t + 1] @ beta
    z = np.column_stack([np.ones(t), res[:-1], np.diff(x_all[:t + 1, 1:], axis=0)])
    a = np.linalg.lstsq(z, np.diff(y_all[:t + 1]), rcond=None)[0]
    # Факторы следующего дня неизвестны: их изменения приняты нулевыми.
    pred.append(y_all[t] + a[0] + a[1] * res[-1])
    naive.append(y_all[t])
    actual.append(y_all[t + 1])
    dates.append(df["date"].iloc[t + 1])
pred, naive, actual = map(np.array, (pred, naive, actual))
rmse = lambda a, b: float(np.sqrt(np.mean((a - b) ** 2)))
mape = lambda a, b: float(np.mean(np.abs(np.exp(a) / np.exp(b) - 1)) * 100)
results["walkforward_1d"] = {
    "n_test": int(len(actual)), "test_start": dates[0].strftime("%Y-%m-%d"),
    "test_end": dates[-1].strftime("%Y-%m-%d"),
    "rmse_log_ecm": rmse(pred, actual), "rmse_log_random_walk": rmse(naive, actual),
    "mape_pct_ecm": mape(pred, actual), "mape_pct_random_walk": mape(naive, actual),
    "direction_hit_rate_ecm": float(np.mean(np.sign(actual - naive) == np.sign(pred - naive))),
}
pd.DataFrame({"date": dates, "imoex_actual": np.exp(actual), "imoex_pred_ecm": np.exp(pred),
              "imoex_pred_rw": np.exp(naive)}).to_csv(f"{WORKDIR}/walkforward.csv", index=False)

# ==================== 5. Fair value ====================
df["fair_value"] = np.exp(model.predict(X))
df["deviation"] = df["imoex"] / df["fair_value"] - 1
df.to_csv(f"{WORKDIR}/imoex_model_output.csv", index=False)
last = df.iloc[-1]
results["fair_value_now"] = {
    "date": last["date"].strftime("%Y-%m-%d"), "imoex_actual": float(last["imoex"]),
    "fair_value": float(last["fair_value"]), "deviation_pct": float(last["deviation"] * 100),
    "inputs": {k: float(last[k]) for k in ["urals", "urals_ma3m", "brent", "usdrub", "ofz5y"]},
}

with open(f"{WORKDIR}/model_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

c = results["model"]["coefficients"]
print(f"n={model.nobs:.0f}, R²={model.rsquared:.3f}")
for k in c:
    print(f"  {k:16s} {c[k]['value']:+.4f}  t={c[k]['t']:+.2f}")
print(f"Коинтеграция: stat={stat:.2f}, p={p_value:.3f}")
print(f"ECM: γ={gamma:+.5f}, полураспад {results['ecm']['half_life_days']:.0f} сессий")
fv = results["fair_value_now"]
print(f"{fv['date']}: IMOEX {fv['imoex_actual']:.2f}, fair value {fv['fair_value']:.0f}, отклонение {fv['deviation_pct']:+.1f}%")
