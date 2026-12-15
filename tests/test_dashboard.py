import json
import re
import sys
import unittest
from pathlib import Path

import pandas as pd
import numpy as np

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/"scripts"))
from validation import forecast_asof, HORIZONS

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
        self.assertAlmostEqual(sum(s["weights"].values()), 1)
        self.assertEqual(self.data.date.iloc[-1],n["date"])
        for row in s["scenarios_6m"]:
            self.assertIn(row["name"],s["weights"])
            oil = (d["daily"][-1][7] + row["brent"] * row["usdrub"])/2
            for key, (a,b,c) in d["models"].items():
                fair = np.exp(a + b*np.log(oil) + c*row["ofz5y"])
                dev = n[f"dev_{key}_pct"]/100*np.exp(-s["reversion"]["gamma"]*126)
                ret = 100*(fair*(1+dev)/n["imoex"]-1)
                self.assertAlmostEqual(ret,row[f"return_6m_{key}_ecm"],delta=.00501)

    def test_forecast_does_not_read_future(self):
        f = self.data
        t = len(f)-260
        x = np.column_stack([np.ones(len(f)),np.log(f.brent_rub_ma3m), f.ofz5y])
        y = np.log(f.imoex.to_numpy()).copy()
        idx = f.date.searchsorted("2022-02-24")
        initial = forecast_asof(x,y,f.brent_rub[t],idx,t)
        x[t+1:,:] = np.nan
        y[t+1:] = np.nan
        self.assertEqual(initial,forecast_asof(x,y,f.brent_rub[t],idx,t))

    def test_horizons_and_forecast_errors(self):
        positions = dict(zip(self.data.date,self.data.index))
        for model in ['A','B']:
            for h in HORIZONS:
                stats = self.payload["validation"][f"{model}{h}"]
                self.assertGreater(stats["n"],0)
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

    def test_archive_has_one_forecast_per_key(self):
        records = self.payload["archive"]
        self.assertEqual(len({tuple(r[:4]) for r in records}),len(records))

if __name__ == "__main__":
    unittest.main()
