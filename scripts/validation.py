"""Expanding-window forecasts: inputs end at the origin, outcomes used only for scoring."""
import numpy as np
import pandas as pd

HORIZONS = [1, 3, 6, 12, 24]


def forecast_asof(x, y, oil_spot, split, t):
    """x = intercept, log oil MA, OFZ. Only slices through t supplied by caller."""
    x = x[:t+1]
    y = y[:t+1]
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    residual = y - x @ beta
    z = np.column_stack([np.ones(t), residual[:-1], np.diff(x[:, 1:], axis=0)])
    gamma = max(0., -np.linalg.lstsq(z, np.diff(y), rcond=None)[0][1])
    end = x[-1].copy()
    end[1] = np.log((np.exp(end[1]) + oil_spot) / 2)
    result = {}
    for model in ["A", "B"]:
        if model == "B":
            if t < split + 125:
                continue
            # Fully interacted dummy = independent OLS in the second regime.
            beta = np.linalg.lstsq(x[split:], y[split:], rcond=None)[0]
        dev = np.expm1(y[-1] - x[-1] @ beta)
        for h in HORIZONS:
            result[model, h] = np.exp(end @ beta) * (1 + dev * np.exp(-gamma*21*h))
    return result


def walk(df):
    x = np.column_stack([np.ones(len(df)), np.log(df.brent_rub_ma3m), df.ofz5y])
    y = np.log(df.imoex.to_numpy())
    split = df.date.searchsorted(pd.Timestamp("2022-02-24"))
    spot = df.brent_rub.to_numpy()
    dates = df.date.dt.strftime("%Y-%m-%d").to_numpy()
    rows = []
    # Common evaluation period to compare both models under identical conditions.
    for t in range(max(1000, split + 125), len(df)-21, 5):
        predictions = forecast_asof(x, y, spot[t], split, t)
        for (model, h), target in predictions.items():
            j = t + 21*h
            if j < len(df):
                rows.append([model, h, dates[t], dates[j], np.exp(y[t]), target, np.exp(y[j])])
    table = pd.DataFrame(rows, columns=["model","months","origin","end","start","target","actual"])
    out = {}
    for (model, h), g in table.groupby(["model", "months"]):
        error = np.log(g.actual / g.target)
        out[f"{model}{h}"] = {
            "n": len(g), "first": g.origin.iloc[0], "last": g.end.iloc[-1],
            "hit": 100 * (np.sign(g.target-g.start) == np.sign(g.actual-g.start)).mean(),
            "mae": 100 * ((g.target-g.actual).abs()/g.start).mean(),
            "naive": 100 * ((g.start-g.actual).abs()/g.start).mean(),
            "range": np.exp(error.quantile([.1, .9])).tolist(),
            "rows": g[["origin","end","start","target","actual"]].round(2).values.tolist()
        }
    return out, table


def incremental_tests(f, erp, geo, extras):
    """One-month test with a 21-session embargo on labels not yet observable."""
    i = f.set_index("date")
    d = pd.DataFrame(index=i.index)
    d["y"] = np.log(i.imoex.shift(-21)/i.imoex)
    d["oil"] = np.log(i.brent_rub_ma3m).diff(21)
    d["rate"] = i.ofz5y.diff(21)
    d["momentum"] = np.log(i.imoex).diff(21)
    e = erp.set_index("date")
    for col in ["eps_fwd","erp","dy"]:
        d[col] = e[col].reindex(d.index, method="ffill", tolerance=pd.Timedelta(days=7))
    d["eps_fwd"] = np.log(d.eps_fwd).diff(21)
    d["p12"] = geo.set_index("date").p_synthetic_raw.dropna().reindex(
        d.index, method="ffill", tolerance=pd.Timedelta(days=7)).diff(21)
    for name, series in extras.items():
        d[name] = series.reindex(d.index, method="ffill", tolerance=pd.Timedelta(days=45 if name=="real" else 7))
        if name == "real":
            d[name] = ((1+i.ofz5y/100)/(1+d[name]/100)-1)*100
    results = []
    base = ["oil","rate","momentum"]
    for col in ["eps_fwd","erp","dy","p12", *extras]:
        d1 = d[base+[col,"y"]].dropna()
        # Do not let gaps in source observations move future targets into training.
        if len(d1) < 190:
            results.append([col,0,None,None])
            continue
        x = np.column_stack([np.ones(len(d1)), d1[base+[col]].values])
        y = d1.y.to_numpy()
        errors = []
        for j in range(max(126, int(.6*len(y))),len(y),5):
            n = j-21
            estimates = [a[j] @ np.linalg.lstsq(a[:n],y[:n],rcond=None)[0] for a in (x[:,:-1], x)]
            errors.append(np.abs(np.expm1(estimates) - np.expm1(y[j]))*100)
        results.append([col,len(errors),*np.mean(errors,axis=0).tolist()])
    return results
