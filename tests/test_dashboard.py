import json
import re
import sys
import unittest
from pathlib import Path

import pandas as pd
import numpy as np

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/"scripts"))
from validation import design, forecast_asof, HORIZONS

class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        html = (repo / "index.html").read_text()
        cls.payload = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',html).group(1))
        cls.data = pd.read_csv(repo/"data/imoex_model_output.csv")

    def test_scenarios(self):
        d = self.payload
        s = d["scenario"]
        n = s["starting"]
        a, oil_k, fx_k, rate_k = d["coef"]
        self.assertAlmostEqual(sum(s["weights"].values()), 1)
        self.assertEqual(self.data.date.iloc[-1],n["date"])
        self.assertAlmostEqual(d["daily"][-1][6], n["urals_ma3m"], places=4)
        for row in s["scenarios_6m"]:
            self.assertIn(row["name"],s["weights"])
            oil = (n["urals_ma3m"] + row["urals"])/2
            fair = np.exp(a + oil_k*np.log(oil) + fx_k*np.log(row["usdrub"]) + rate_k*row["ofz5y"])
            dev = n["dev_pct"]/100*np.exp(-s["reversion"]["gamma"]*126)
            ret = 100*(fair*(1+dev)/n["imoex"]-1)
            self.assertAlmostEqual(ret,row["return_6m_ecm"],delta=.00501)

    def test_presets_follow_report_and_spread(self):
        s = self.payload["scenario"]
        spread = s["spread"]["value"]
        for h in HORIZONS:
            rows = s["presets"][str(h)]
            self.assertEqual([r["name"] for r in rows], list(s["weights"]))
            for r in rows[:3]:
                self.assertAlmostEqual(r["ofz5y"], r["ofz10y"] - spread, delta=0.006)
        self.assertTrue(all(r["column"] == "2027" for h in HORIZONS for r in s["presets"][str(h)][:3]))

    def test_status_quo_uses_latest_inputs_at_every_horizon(self):
        s = self.payload["scenario"]
        for h in HORIZONS:
            rows = [r for r in s["presets"][str(h)] if r["name"] == "Статус-кво"]
            self.assertEqual(len(rows), 1)
            for key in ("urals", "usdrub", "ofz5y"):
                self.assertEqual(rows[0][key], s["starting"][key])

    def test_status_quo_matches_fair_value(self):
        d = self.payload
        n = d["scenario"]["starting"]
        a, oil_k, fx_k, rate_k = d["coef"]
        fair = np.exp(a + oil_k*np.log(n["urals_ma3m"]) + fx_k*np.log(n["usdrub"]) + rate_k*n["ofz5y"])
        self.assertAlmostEqual(fair, n["fair"], delta=.01)
        self.assertAlmostEqual(fair, d["daily"][-1][2], delta=.01)

    def test_forecast_does_not_read_future(self):
        f = self.data
        t = len(f)-260
        x = design(f)
        y = np.log(f.imoex.to_numpy()).copy()
        initial = forecast_asof(x,y,f.urals[t],t)
        x[t+1:,:] = np.nan
        y[t+1:] = np.nan
        self.assertEqual(initial,forecast_asof(x,y,f.urals[t],t))

    def test_horizons_and_forecast_errors(self):
        positions = dict(zip(self.data.date,self.data.index))
        for h in HORIZONS:
            stats = self.payload["validation"][str(h)]
            self.assertGreater(stats["n"],0)
            self.assertLess(stats["r2"],1)
            for origin,end,start,target,actual in stats["rows"]:
                self.assertEqual(positions[end]-positions[origin],21*h)
                self.assertAlmostEqual(actual,self.data.imoex[positions[end]],delta=.01)
                self.assertGreater(target,0)
            self.assertLess(stats["range"][0],stats["range"][1])

    def test_clean_prices_and_dated_sources(self):
        d = self.data
        np.testing.assert_allclose(d.brent_rub,d.brent*d.usdrub)
        np.testing.assert_allclose(d.brent_rub_ma3m.iloc[62:], d.brent_rub.rolling(63).mean().iloc[62:])
        spot = pd.read_csv(repo/"data/brent_daily.csv")
        self.assertAlmostEqual(d.brent.iloc[-1],spot.loc[spot.date<=d.date.iloc[-1],"brent"].iloc[-1])
        self.assertEqual(self.payload["sources"]["ERP · EPS и P/E"],self.payload["erp"][-1][0])
        self.assertEqual(len(set(d.date)),len(d))

    def test_urals_matches_official_monthly_average(self):
        f = self.data.assign(date=pd.to_datetime(self.data.date))
        f = f[f.date < "2024-01-01"].set_index("date")
        official = pd.read_csv(repo/"data/urals_monthly.csv").set_index("month").urals
        months = f.urals.groupby(f.index.strftime("%Y-%m")).mean()
        # The model sample starts after the 63-session window fills, so the first month can be partial.
        np.testing.assert_allclose(months.iloc[1:], official.reindex(months.index[1:]), atol=0.5)
        self.assertTrue((self.data.urals > 0).all())

    def test_archive_has_one_forecast_per_key(self):
        records = self.payload["archive"]
        self.assertEqual(len({tuple(r[:3]) for r in records}),len(records))

if __name__ == "__main__":
    unittest.main()
