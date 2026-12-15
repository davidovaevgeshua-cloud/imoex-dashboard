"""Build the standalone HTML from the same model snapshot as the daily pipeline."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import os

import numpy as np
import pandas as pd

from erp_source import dps
from validation import walk, incremental_tests, HORIZONS

ROOT = Path(os.environ["WORKDIR"])
ASSETS = Path(__file__).parent / "ui"
MODEL = "U"  # archive label of the model on Urals ($), USD/RUB and OFZ; earlier labels A, B, F stay as history
COEFFICIENTS = ["const", "log_urals_ma3m", "log_usdrub", "ofz5y"]


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text())


def frame(name):
    return pd.read_csv(ROOT / (name + ".csv"), parse_dates=["date"]).sort_values("date").reset_index(drop=True)


def series(df, cols, precision=4):
    s = df[["date", *cols]].copy()
    s["date"] = s.date.dt.strftime("%Y-%m-%d")
    return json.loads(s.to_json(orient="values", double_precision=precision))


def asdate(ts):
    return str(ts.date())


def archive(f, snapshot, coefficients, persist, built):
    """First published scenario targets per trading date. Do not backfill past forecasts.
    Rows labelled A, B or F were produced by earlier models and stay in the CSV as history."""
    path = ROOT / "forecast_archive.csv"
    s = snapshot["starting"]
    book = pd.read_csv(path) if path.exists() else pd.DataFrame()
    const, oil, fx, rate = coefficients
    rows = []
    for h in HORIZONS:
        # Report presets differ by horizon (nearest report column).
        for scenario in snapshot["presets"][str(h)]:
            log_oil = np.log((s["urals_ma3m"]+scenario["urals"])/2)
            fair = np.exp(const+oil*log_oil+fx*np.log(scenario["usdrub"])+rate*scenario["ofz5y"])
            dev = s["dev_pct"]/100*np.exp(-snapshot["reversion"]["gamma"]*21*h)
            rows.append(dict(date=s["date"], model=MODEL, name=scenario["name"], months=h,
                             start=s["imoex"], target=round(fair*(1+dev), 2), built_msk=built))
    if persist:
        book = pd.concat([book,pd.DataFrame(rows)]).drop_duplicates(["date","model","name","months"])
        book.to_csv(path, index=False)
    if book.empty:
        return []
    book = book[book.model == MODEL]
    dates = f.date.dt.strftime("%Y-%m-%d").tolist()
    pos = {d:i for i,d in enumerate(dates)}
    values = []
    for rec in book.itertuples():
        j = pos.get(rec.date, len(f)) + rec.months*21
        values.append([rec.date,rec.name,rec.months,rec.start,rec.target,
                       dates[j] if j<len(f) else None, float(f.imoex.iloc[j]) if j<len(f) else None, getattr(rec, "built_msk", rec.date)])
    return values


def optional_inputs():
    # Optional public series must be explicitly placed in the project's data folder.
    extra, market = {}, {}
    market["brent"] = series(frame("brent_spot"), ["brent_spot"])
    if (ROOT / 'oil_spot.csv').exists():
        spot = frame("oil_spot").drop_duplicates("date", keep="last").dropna(subset=["urals","brent_spot"])
        if spot.empty or not (spot[["urals","brent_spot"]] > 0).all().all():
            raise ValueError("Некорректные спот-котировки")
        spot["discount"] = spot.brent_spot - spot.urals
        extra["discount"] = spot.set_index("date").discount
        market["spot"] = series(spot, ["urals","brent_spot","discount"])
    if (ROOT / 'inflation_expectations.csv').exists():
        inf = frame("inflation_expectations").drop_duplicates("date", keep="last")
        extra["real"] = inf.set_index("date").inflation_pct
        market["inflation"] = series(inf, ["inflation_pct"])
    return extra, market


def snapshot(persist):
    f = frame("imoex_model_output")
    s = read("scenario_results")
    m = read("model_results")
    now = s["starting"]
    assert now["date"] == asdate(f.date.iloc[-1]) == m["fair_value_now"]["date"]
    assert np.isclose(now["imoex"], f.imoex.iloc[-1])
    assert abs(sum(s["weights"].values()) - 1) < 1e-8
    coeff = [m["model"]["coefficients"][k]["value"] for k in COEFFICIENTS]
    erp = frame("erp_daily")
    erp = erp.loc[erp.date<=f.date.iloc[-1]].copy()
    erp["dps"] = erp.date.map(dps)
    erp["dy"] = erp.dps/erp.imoex
    geo = frame("synthetic_index")
    decomp = frame("geo_decomposition")
    extra, market = optional_inputs()
    validation, history = walk(f)
    history.round(6).to_csv(ROOT / "validation.csv", index=False)
    positions = frame("backtest_positions")
    assert positions.date.iloc[-1] == f.date.iloc[-1]
    dates = {key:asdate(frame(file).date.max()) for key,file in
             [("IMOEX","imoex_daily"),("Urals · TankerMap","urals_tankermap"),("Brent · FORTS","brent_daily"),("USD/RUB · ЦБ","usdrub_cbr")]}
    dates["Brent спот · EIA"] = market["brent"][-1][0]
    dates.update({"ОФЗ 5 лет":asdate(max(erp.date.max(),frame("ofz5y_cache").date.max())),
                  "ERP · EPS и P/E":asdate(erp.date.max()),
                  "Polymarket":asdate(geo.dropna(subset=["p_synthetic_raw"]).date.max()),
                  "Kalshi":asdate(geo.dropna(subset=["k12"]).date.max())})
    if "spot" in market:
        dates["Спот · Urals и Brent"] = market["spot"][-1][0]
    if "inflation" in market:
        dates["Ожидания инфляции"] = market["inflation"][-1][0]
    msk = timezone(timedelta(hours=3))
    built = datetime.now(msk).strftime("%d.%m.%Y %H:%M")
    return dict(built=built, sources=dates,
                warnings=os.getenv("FEED_WARNINGS",""), scenario=s, coef=coeff,
                model=m, dps=dps(f.date.iloc[-1]), dpsDate=read("dps_revisions")[-1][0],
                erp=series(erp, ["eps_fwd","pe","erp","dps","dy","imoex","ofz5y"],7),
                market=market,
                # Each array uses the same order as the series legend in ui/app.js.
                daily=series(f, ["imoex","fair_value","urals","usdrub","ofz5y",
                                 "urals_ma3m","brent","brent_ma3m","deviation"],6),
                geo=series(geo, ["p_synthetic_raw","k12"],6), g=read("model_extended"),
                decomp=series(decomp, ["r","c_eps","c_pe","c_ofz","c_geo","c_erp"]),
                validation=validation, tests=incremental_tests(f,erp,geo,extra),
                archive=archive(f,s,coeff,persist,built), s4=int(positions.signal_S4.iloc[-1]),
                s4Dev=float(positions.deviation_pct.iloc[-1]), strategies=read("backtest_summary")["results"],
                startStrategy=asdate(positions.dropna(subset=["deviation_pct"]).date.min()))


def build():
    data = snapshot(os.getenv("RECORD_RELEASE")=="1")
    payload = json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    html = (ASSETS/"page.html").read_text().replace("/*STYLES*/",(ASSETS/"style.css").read_text())
    html = html.replace("/*APPLICATION*/",(ASSETS/"app.js").read_text()).replace("/*PAYLOAD*/",payload)
    (ROOT / "IMOEX_model_dashboard.html").write_text(html)
    print("Сборка",data["built"],"МСК,",len(html),"символов")


if __name__ == "__main__":
    build()
