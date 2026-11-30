"""
Геофактор Polymarket «вероятность перемирия в течение 12 месяцев» (constant maturity).

Зачем: сырая цена каждого рынка Polymarket зависит от срока до экспирации
(контракт «к 31.12» дешевеет по мере приближения даты), а при переходе на
следующий контракт ряд прыгает. Поэтому каждую цену переводим в кумулятивную
интенсивность H = -ln(1 - p) и интерполируем её на горизонт 12 месяцев:
    p12 = 1 - exp(-H(1 год)).
Если рынка со сроком >= 1 года нет, H экстраполируется из ближайшего срока
при допущении постоянной интенсивности.

Источники:
  - до 08.05.2026: цепочка рынков «ceasefire» (polymarket_ceasefire_raw.csv,
    fetch_polymarket2.py). 08–09.05.2026 эти рынки закрылись по факту
    краткосрочного перемирия;
  - с 14.05.2026: новые серии со строгим определением
    «russia-x-ukraine-ceasefire-by» и «russia-x-ukraine-ceasefire-agreement-by»
    (несколько сроков до 2027 года).

Фильтры: срок до экспирации >= 45 дней, 0 < p < 0.97.
Выход: polymarket_cm12_markets.csv (сырые цены новых серий),
       polymarket_cm12.csv (date, p12, n_mkts, gen).
"""
import json
import os
import time

import numpy as np
import pandas as pd
import requests

WORKDIR = os.environ.get("WORKDIR", "/home/user/workspace")

OLD_RAW = f"{WORKDIR}/polymarket_ceasefire_raw.csv"
NEW_RAW = f"{WORKDIR}/polymarket_cm12_markets.csv"
OUT = f"{WORKDIR}/polymarket_cm12.csv"

OLD_END = pd.Timestamp("2026-05-08")
NEW_EVENTS = ["russia-x-ukraine-ceasefire-by", "russia-x-ukraine-ceasefire-agreement-by"]
MIN_DAYS = 45
MAX_P = 0.97
TARGET_Y = 1.0


def fetch_new_events():
    rows = []
    for slug in NEW_EVENTS:
        r = requests.get(f"https://gamma-api.polymarket.com/events?slug={slug}", timeout=20)
        r.raise_for_status()
        ev = r.json()
        if not ev:
            print(f"  {slug}: событие не найдено")
            continue
        for m in ev[0]["markets"]:
            token = json.loads(m["clobTokenIds"])[0]
            h = requests.get(
                "https://clob.polymarket.com/prices-history",
                params=dict(market=token, interval="max", fidelity=1440),
                timeout=30,
            )
            if not h.ok:
                print(f"  {m['question']}: HTTP {h.status_code}")
                continue
            hist = h.json().get("history", [])
            for p in hist:
                rows.append(dict(event=slug, market=m["question"], market_end=m["endDate"][:10],
                                 t=p["t"], price=p["p"], volume=float(m.get("volume") or 0)))
            print(f"  {m['question']}: {len(hist)} точек")
            time.sleep(0.1)
    if not rows:
        return None
    d = pd.DataFrame(rows)
    d["date"] = pd.to_datetime(d["t"], unit="s").dt.normalize()
    d = (d.sort_values("t")
           .groupby(["event", "market", "market_end", "date"], as_index=False)
           .agg(price=("price", "last"), volume=("volume", "last")))
    return d


def constant_maturity(g):
    g = g.sort_values("T")
    if g["T"].min() <= TARGET_Y <= g["T"].max():
        H = np.interp(TARGET_Y, g["T"], g["H"])
    else:
        r = g.iloc[(g["T"] - TARGET_Y).abs().argmin()]
        H = r["H"] / r["T"] * TARGET_Y
    return pd.Series({"p12": 1 - np.exp(-H), "n_mkts": len(g), "gen": g["gen"].iloc[0]})


def main():
    try:
        new = fetch_new_events()
        if new is not None and len(new):
            new.to_csv(NEW_RAW, index=False)
    except Exception as e:
        print(f"Ошибка загрузки новых рынков: {e}")
        new = None
    if new is None:
        if not os.path.exists(NEW_RAW):
            raise SystemExit("нет данных новых рынков Polymarket")
        print("Используем кэш", NEW_RAW)
        new = pd.read_csv(NEW_RAW)

    old = pd.read_csv(OLD_RAW, parse_dates=["date", "market_end"])
    old = old[old["date"] <= OLD_END][["date", "price", "slug", "market_end"]].rename(columns={"slug": "market"})
    new = new.copy()
    new["date"] = pd.to_datetime(new["date"])
    new["market_end"] = pd.to_datetime(new["market_end"])
    new = new[new["date"] > OLD_END][["date", "price", "market", "market_end"]]

    m = pd.concat([old.assign(gen="old"), new.assign(gen="new")], ignore_index=True)
    m["T"] = (m["market_end"] - m["date"]).dt.days / 365.25
    m = m[(m["T"] >= MIN_DAYS / 365.25) & (m["price"] > 0) & (m["price"] < MAX_P)].copy()
    m["H"] = -np.log(1 - m["price"])

    s = m.groupby("date")[["T", "H", "gen"]].apply(constant_maturity).reset_index()
    s.to_csv(OUT, index=False)
    print(f"\nГеофактор p12: {len(s)} дней, {s['date'].min().date()} → {s['date'].max().date()}")
    print(f"Последнее значение: {s['p12'].iloc[-1]:.3f} ({int(s['n_mkts'].iloc[-1])} рынков)")


if __name__ == "__main__":
    main()
