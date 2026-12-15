"""Expanding-window forecasts: inputs end at the origin, outcomes used only for scoring."""
import numpy as np
import pandas as pd

HORIZONS = [1, 3, 6, 12, 24]
FIRST_ORIGIN = 1000  # about four years of history before the first forecast (03.2018)


def design(df):
    """Intercept, log Brent (USD, 63-session mean), log USD/RUB, OFZ 5Y."""
    return np.column_stack([np.ones(len(df)), np.log(df.brent_ma3m), np.log(df.usdrub), df.ofz5y])


def forecast_asof(x, y, oil_spot, t):
    """Status-quo targets. Only rows through t are used; oil_spot is the Brent price at t."""
    x = x[:t+1]
    y = y[:t+1]
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    residual = y - x @ beta
    z = np.column_stack([np.ones(t), residual[:-1], np.diff(x[:, 1:], axis=0)])
    gamma = max(0., -np.linalg.lstsq(z, np.diff(y), rcond=None)[0][1])
    end = x[-1].copy()
    end[1] = np.log((np.exp(end[1]) + oil_spot) / 2)
    dev = np.expm1(residual[-1])
    return {h: np.exp(end @ beta) * (1 + dev * np.exp(-gamma*21*h)) for h in HORIZONS}


def walk(df):
    x = design(df)
    y = np.log(df.imoex.to_numpy())
    spot = df.brent.to_numpy()
    dates = df.date.dt.strftime("%Y-%m-%d").to_numpy()
    rows = []
    for t in range(FIRST_ORIGIN, len(df)-21, 5):
        for h, target in forecast_asof(x, y, spot[t], t).items():
            j = t + 21*h
            if j < len(df):
                rows.append([h, dates[t], dates[j], np.exp(y[t]), target, np.exp(y[j])])
    table = pd.DataFrame(rows, columns=["months","origin","end","start","target","actual"])
    out = {}
    for h, g in table.groupby("months"):
        error = np.log(g.actual / g.target)
        r, p = np.log(g.actual / g.start), np.log(g.target / g.start)
        out[str(h)] = {
            "n": len(g), "first": g.origin.iloc[0], "last": g.end.iloc[-1],
            "hit": 100 * (np.sign(g.target-g.start) == np.sign(g.actual-g.start)).mean(),
            "mae": 100 * ((g.target-g.actual).abs()/g.start).mean(),
            "naive": 100 * ((g.start-g.actual).abs()/g.start).mean(),
            # Share of the squared error of the no-change forecast removed by the model.
            "r2": 1 - ((r-p)**2).sum() / (r**2).sum(),
            "range": np.exp(error.quantile([.1, .9])).tolist(),
            "rows": g[["origin","end","start","target","actual"]].round(2).values.tolist()
        }
    return out, table


def incremental_tests(f, erp, geo, extras):
    """One-month test with a 21-session embargo on labels not yet observable."""
    i = f.set_index("date")
    d = pd.DataFrame(index=i.index)
    d["y"] = np.log(i.imoex.shift(-21)/i.imoex)
    d["oil"] = np.log(i.brent_ma3m).diff(21)
    d["fx"] = np.log(i.usdrub).diff(21)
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
    base = ["oil","fx","rate","momentum"]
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
