"""
Блок «Геополитический фактор» в IMOEX_model_dashboard.html.
Все цифры берутся из model_extended.json / synthetic_index.csv / geo_decomposition.csv
(см. synthetic_index.py), ничего не захардкожено.
"""
import json
import os as _os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

WORKDIR = _os.environ.get("WORKDIR", "/home/user/workspace")

synth = pd.read_csv(f"{WORKDIR}/synthetic_index.csv", parse_dates=["date"])
weekly = pd.read_csv(f"{WORKDIR}/synthetic_index_merged.csv", parse_dates=["date"])
dec = pd.read_csv(f"{WORKDIR}/geo_decomposition.csv", parse_dates=["date"])
M = json.load(open(f"{WORKDIR}/model_extended.json", encoding="utf-8"))

C_POLY, C_KALSHI, C_IMOEX = "#2563eb", "#f59e0b", "#16a34a"
LEGEND = dict(orientation="h", y=-0.18)


def fmt(x, nd=2, sign=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return s.replace(".", ",").replace("-", "−")


# === График 1: геофактор и IMOEX ===
fig1 = make_subplots(specs=[[{"secondary_y": True}]])
poly = synth.dropna(subset=["p_synthetic_raw"])
kal = synth.dropna(subset=["k12"])
fig1.add_trace(go.Scatter(x=poly["date"], y=poly["p_synthetic_raw"] * 100,
    name="Polymarket: перемирие в течение 12 мес.", line=dict(color=C_POLY, width=2)), secondary_y=False)
fig1.add_trace(go.Scatter(x=kal["date"], y=kal["k12"] * 100,
    name="Kalshi: встреча Зеленского и Путина, 12 мес.-экв. (контроль)",
    line=dict(color=C_KALSHI, width=1.4, dash="dot")), secondary_y=False)
fig1.add_trace(go.Scatter(x=weekly["date"], y=weekly["imoex"], name="IMOEX (неделя)",
    line=dict(color=C_IMOEX, width=1.4)), secondary_y=True)
fig1.add_vline(x=pd.Timestamp("2026-05-11"), line=dict(color="#94a3b8", dash="dash", width=1))
fig1.add_annotation(x=pd.Timestamp("2026-05-11"), y=1.04, yref="paper", showarrow=False,
    text="новая серия рынков Polymarket", font=dict(size=11, color="#64748b"))
fig1.update_layout(title="Геофактор: вероятность перемирия в течение 12 месяцев vs IMOEX",
    hovermode="x unified", height=440, template="plotly_white", legend=LEGEND)
fig1.update_yaxes(title_text="Вероятность, %", secondary_y=False, range=[0, 100])
fig1.update_yaxes(title_text="IMOEX", secondary_y=True, showgrid=False)

# === График 2: разложение накопленной доходности: прибыль и P/E ===
fig2 = go.Figure()
for col, name, color, width, dash in [
        ("r", "IMOEX факт", "#0f172a", 2.4, "solid"),
        ("c_eps", "Прогноз прибыли (EPS NTM)", "#16a34a", 2, "solid"),
        ("c_pe", "P/E, всего", "#7c3aed", 2, "solid"),
        ("c_ofz", "  в т.ч. ставка ОФЗ 5Y", "#a78bfa", 1.3, "dot"),
        ("c_geo", "  в т.ч. геофактор", C_POLY, 1.3, "dot"),
        ("c_erp", "  в т.ч. премия за риск и прочее", "#94a3b8", 1.3, "dot")]:
    fig2.add_trace(go.Scatter(x=dec["date"], y=dec[col], name=name,
                              line=dict(color=color, width=width, dash=dash)))
fig2.add_hline(y=0, line=dict(color="#cbd5e1", width=1))
fig2.update_layout(title=f"Из чего сложилась доходность IMOEX с {M['decomp_from']}: прибыль и оценка, накопленно, %",
    hovermode="x unified", height=440, template="plotly_white", yaxis_title="%", legend=LEGEND)

# === Таблицы ===
cmp_rows = ""
for r in M["comparison"]:
    best = r["key"] == "p12"
    td = (lambda v: f"<td><b>{v}</b></td>") if best else (lambda v: f"<td>{v}</td>")
    cmp_rows += ("<tr>" + td(r["label"]) + td(r["period"]) + td(r["n"]) + td(fmt(r["corr"], sign=True))
                 + td(fmt(r["t"], sign=True)) + td(f"{fmt(r['r2_base'], 3)} → {fmt(r['r2'], 3)}")
                 + td(fmt(r["r2_oos_2026"], 3)) + "</tr>\n")

year_rows = "".join(
    f"<tr><td>{y['year']}</td><td>{y['n']}</td><td>{fmt(y['corr'], sign=True)}</td>"
    f"<td>{fmt(y['beta'] * 10, 2, sign=True)}%</td><td>{fmt(y['t'], sign=True)}</td></tr>\n"
    for y in M["by_year"])

b = M["coefficients"]["d_p12"]
dl = M["decomp_last"]
L = M["decomp_levels"]
PM = M["pe_model"]

html_block = f"""
<div class="section" id="synthetic-index">
  <h2>Геополитический фактор</h2>
  <div class="calc-results">
    <div class="result-card highlight-card">
      <div class="result-label">Вероятность перемирия за 12 мес. на {M['last_date']}</div>
      <div class="result-value">{fmt(M['last_p12'] * 100, 1)}%</div>
      <div class="result-sub">Polymarket, {M['last_n_mkts']} рынков; за 4 недели {fmt(M['p12_change_4w_pp'], 1, sign=True)} п.п.</div>
    </div>
    <div class="result-card">
      <div class="result-label">Чувствительность IMOEX</div>
      <div class="result-value">{fmt(M['effect_10pp_pct'], 2, sign=True)}%</div>
      <div class="result-sub">на +10 п.п. вероятности за неделю, t = {fmt(b['t'], 2)}</div>
    </div>
    <div class="result-card">
      <div class="result-label">Контроль: Kalshi на {M['last_k12_date']}</div>
      <div class="result-value">{fmt(M['last_k12'] * 100, 1)}%</div>
      <div class="result-sub">встреча до 20.01.2029, пересчёт на 12 мес.</div>
    </div>
  </div>

  <div class="chart-container">{fig1.to_html(full_html=False, include_plotlyjs=False, div_id="synth_main")}</div>
  <div class="chart-container">{fig2.to_html(full_html=False, include_plotlyjs=False, div_id="synth_decomp")}</div>

  <h3>Разложение доходности с {M['decomp_from']} по {M['last_date']}</h3>
  <table class="stats-table">
    <thead><tr><th>Компонент</th><th>Было</th><th>Стало</th><th>Вклад в IMOEX, п.п.</th></tr></thead>
    <tbody>
      <tr><td><b>IMOEX</b></td><td>—</td><td>—</td><td><b>{fmt(dl['r'], 1, sign=True)}</b></td></tr>
      <tr><td>Прогноз прибыли индекса на 12 мес. (EPS NTM)</td><td>{fmt(L['eps_start'], 0)}</td><td>{fmt(L['eps_end'], 0)}</td><td>{fmt(dl['c_eps'], 1, sign=True)}</td></tr>
      <tr><td>P/E, всего</td><td>{fmt(L['pe_start'], 2)}x</td><td>{fmt(L['pe_end'], 2)}x</td><td>{fmt(dl['c_pe'], 1, sign=True)}</td></tr>
      <tr><td>&nbsp;&nbsp;в т.ч. ставка ОФЗ 5Y</td><td>{fmt(L['ofz_start'], 2)}%</td><td>{fmt(L['ofz_end'], 2)}%</td><td>{fmt(dl['c_ofz'], 1, sign=True)}</td></tr>
      <tr><td>&nbsp;&nbsp;в т.ч. геофактор (вероятность перемирия за 12 мес.)</td><td>{fmt(L['p12_start'], 1)}%</td><td>{fmt(L['p12_end'], 1)}%</td><td>{fmt(dl['c_geo'], 1, sign=True)}</td></tr>
      <tr><td>&nbsp;&nbsp;в т.ч. премия за риск и прочее</td><td>—</td><td>—</td><td>{fmt(dl['c_erp'], 1, sign=True)}</td></tr>
    </tbody>
  </table>
  <p>Модель P/E: {PM['spec']}, n = {PM['n_obs']} (без {PM['n_rev_weeks']} недель с ревизией прогноза EPS), R² = {fmt(PM['r_squared'], 2)}. ОФЗ: +1 п.п. → {fmt(np.expm1(PM['coefficients']['dofz']['value']) * 100, 1, sign=True)}% к P/E (t = {fmt(PM['coefficients']['dofz']['t'], 1, sign=True)}); геофактор: +10 п.п. → {fmt(np.expm1(PM['coefficients']['d_p12']['value'] * 0.1) * 100, 1, sign=True)}% к P/E (t = {fmt(PM['coefficients']['d_p12']['t'], 1, sign=True)}).</p>

  <h3>Какой ряд лучше объясняет IMOEX</h3>
  <p>Модель: {M['spec']}. Вне выборки — обучение до 31.12.2025, проверка на неделях 2026 года.</p>
  <table class="stats-table">
    <thead><tr><th>Версия фактора</th><th>Период</th><th>Недель</th><th>Корр. изменений</th>
      <th>t-stat</th><th>R² без → с фактором</th><th>R² вне выборки 2026</th></tr></thead>
    <tbody>
{cmp_rows}    </tbody>
  </table>

  <h3>Устойчивость по годам (новая версия)</h3>
  <table class="stats-table">
    <thead><tr><th>Год</th><th>Недель</th><th>Корр. изменений</th><th>Эффект +10 п.п.</th><th>t-stat</th></tr></thead>
    <tbody>
{year_rows}    </tbody>
  </table>

  <h3>Как читать</h3>
  <div class="callout" style="background:#f8fafc;border-left:4px solid #2563eb;padding:12px 18px;border-radius:6px;line-height:1.55">
    <p><b>Почему Polymarket в виде 12-месячной вероятности.</b> Цена каждого рынка зависит от срока до экспирации и прыгает при переходе на следующий контракт. Мы переводим цены всех рынков в интенсивность и считаем вероятность перемирия на постоянном горизонте 12 месяцев. Так ряд с 07.2023 остаётся в одной шкале и без склейки с Kalshi. Kalshi (встреча лидеров, тонкий рынок) оставлен как контрольный ряд.</p>
    <p><b>Почему изменения, а не уровни.</b> На уровнях связь геофактора с IMOEX меняет знак между подпериодами — это совпадение трендов, а не зависимость. На недельных изменениях знак устойчиво положительный.</p>
    <p><b>Ограничения.</b> Связь сильная в 2025 году и слабее в 2023–2024 и 2026 годах. 08–09.05.2026 старые рынки закрылись по факту краткосрочного перемирия, с 14.05.2026 используются новые серии со строгим определением; скачок вероятности в эти дни подтверждается и Kalshi (около +19 п.п.). </p>
    <p><b>Разложение.</b> Изменение IMOEX точно раскладывается на изменение прогноза прибыли (EPS NTM из ERP-дашборда) и изменение P/E. Изменение P/E дальше раскладывается по недельной модели на ставку ОФЗ, геофактор и остаток — премию за риск, не связанную со ставками и геополитикой. С {M['decomp_from']} IMOEX изменился на {fmt(dl['r'], 1, sign=True)}%: прибыль {fmt(dl['c_eps'], 1, sign=True)} п.п., P/E {fmt(dl['c_pe'], 1, sign=True)} п.п., из них ОФЗ {fmt(dl['c_ofz'], 1, sign=True)}, геофактор {fmt(dl['c_geo'], 1, sign=True)}, премия за риск {fmt(dl['c_erp'], 1, sign=True)} п.п. EPS NTM меняется ступенями при ревизиях прогноза, поэтому в эти недели P/E зеркально прыгает; в оценку модели такие недели не входят.</p>
  </div>
</div>
"""

# === Вставляем в существующий HTML ===
with open(f"{WORKDIR}/IMOEX_model_dashboard.html","r",encoding="utf-8") as f:
    dashboard = f.read()

# Вставляем перед </body>
if "id=\"synthetic-index\"" in dashboard:
    # Заменяем существующий блок
    import re
    dashboard = re.sub(
        r'<div class="section" id="synthetic-index">.*?</div>\s*(?=<div class="section"|</body>)',
        html_block, dashboard, flags=re.DOTALL)
else:
    # Добавляем перед </body>
    dashboard = dashboard.replace("</body>", html_block + "\n</body>")

# И добавим ссылку в навигацию, если есть
if 'href="#synthetic-index"' not in dashboard and '<nav' in dashboard:
    # Найдём nav и добавим ссылку
    import re
    dashboard = re.sub(
        r'(<nav[^>]*>[\s\S]*?</nav>)',
        lambda m: m.group(1).replace('</nav>',
            '<a href="#synthetic-index">Синт. индекс</a></nav>'),
        dashboard, count=1)

with open(f"{WORKDIR}/IMOEX_model_dashboard.html","w",encoding="utf-8") as f:
    f.write(dashboard)

print(f"Дашборд обновлён, размер {len(dashboard):,} символов")
