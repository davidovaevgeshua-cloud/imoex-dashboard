"use strict";
const $=id=>document.getElementById(id);
const D=JSON.parse($('data').textContent), S=D.scenario, N=S.starting, G=D.g;
const H=[1,3,6,12,24];
const fields=['urals','usdrub','ofz5y'];
const names=['Urals FOB, $/барр.','USD/RUB, ₽','ОФЗ 5 лет, %'];
const limits=[[10,170],[30,180],[0,35]];
const titles={overview:'Индекс Мосбиржи',scenarios:'Сценарный анализ',drivers:'Факторы оценки',geo:'Геополитический фактор',quality:'Проверка модели'};
const fmt=(x,n=2)=>Number.isFinite(x)?x.toLocaleString('ru-RU',{useGrouping:'always',minimumFractionDigits:n,maximumFractionDigits:n}):'—';
const signed=(x,n=2)=>(x<-(.5*10**-n)?'−':x>=.5*10**-n?'+':'')+fmt(Math.abs(x),n);
const pct=(x,n=2)=>signed(x,n)+'%', color=x=>x<0?'down':'up';
const tone=(v,t=pct(v))=>`<b class="${color(v)}">${t}</b>`;
const pp=x=>signed(x)+' п.п.';
const date=x=>x?x.split('-').reverse().join('.'):'—';
const money=x=>fmt(x,0);
const fact=r=>fields.map(k=>r[k]);
const metric=(label,value,detail,accent=false)=>`<div class="metric ${accent?'accent':''}"><span>${label}</span><strong>${value}</strong><small>${detail}</small></div>`;
const line=(name,value)=>`<div class="line"><span>${name}</span><b>${value}</b></div>`;
const table=(heads,items,mark=-1)=>`<div class="scroll"><table><thead><tr>${heads.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${items.map((r,i)=>`<tr class="${i===mark?'mark':''}">${r.map((v,j)=>`<td data-key="${heads[j]}">${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const html=(id,s)=>{$(id).innerHTML=s};
const text=(id,s)=>{$(id).textContent=s};
// D.daily columns: date, IMOEX, fair value, Urals, USD/RUB, OFZ 5Y, Urals 63-session mean ($), Brent (FORTS), its 63-session mean, deviation.
const STATE_VERSION=2; // 2: oil is Urals FOB; links saved for the Brent model are not reused
const current=D.daily.at(-1), ma=current[6], lastERP=D.erp.at(-1);
const [K0,KOIL,KFX,KRATE]=D.coef;
// Scenario presets come from the report, one set per horizon. Manual edits are kept per report column and scenario.
const COLUMNS=[...new Set(H.flatMap(h=>S.presets[h].map(r=>r.column)))];
function rows(h=state.h,edits=state.edits){
  return S.presets[h].map((r,i)=>{const e=edits?.[r.column]?.[i];return e?{...r,urals:e[0],usdrub:e[1],ofz5y:e[2],edited:true}:r});
}
const defaultState=()=>({v:STATE_VERSION,h:6,values:fact(N),w:S.presets[6].map(r=>Math.round(S.weights[r.name]*100)),divs:false,repr:false,edits:{}});
let state=defaultState(), tab='overview';
const valid=(v,i)=>Number.isFinite(v)&&v>=limits[i][0]&&v<=limits[i][1];
function decode(raw){
  const a=JSON.parse(raw);
  if(!a||a.v!==STATE_VERSION||!H.includes(a.h)||!Array.isArray(a.values)||a.values.length!==3||!a.values.every(valid)||
    !Array.isArray(a.w)||a.w.length!==4||!a.w.every(n=>Number.isFinite(n)&&n>=0&&n<=100)||
    typeof a.divs!=='boolean'||typeof a.repr!=='boolean')throw Error('state');
  const edits={};
  for(const [col,byRow] of Object.entries(a.edits||{})){
    if(!COLUMNS.includes(col)||typeof byRow!=='object')throw Error('state');
    for(const [i,vals] of Object.entries(byRow)){
      if(!['0','1','2'].includes(i)||!Array.isArray(vals)||vals.length!==3||!vals.every(valid))throw Error('state');
      (edits[col]??={})[i]=vals;
    }
  }
  return {v:STATE_VERSION,h:a.h,values:a.values,w:a.w,divs:a.divs,repr:a.repr,edits};
}
const hash=new URLSearchParams(location.hash.slice(1));
try{if(hash.has('s'))state=decode(hash.get('s'))}catch{notify('Ссылка некорректна или создана для прежней модели на Brent. Показаны текущие значения факторов.')}
if(Object.hasOwn(titles,hash.get('tab')))tab=hash.get('tab');
function notify(msg){text('toast',msg);$('toast').hidden=false;clearTimeout(notify.timer);notify.timer=setTimeout(()=>$('toast').hidden=true,3500)}
const logValue=(oil,fx,rate)=>K0+KOIL*Math.log(oil)+KFX*Math.log(fx)+KRATE*rate;
const scenarioOil=oil=>(ma+oil)/2;
const logFair=([oil,fx,rate])=>logValue(scenarioOil(oil),fx,rate);
// The market reference always uses the latest three inputs, independent of scenario edits.
function marketSnapshot(){
  const fair=Math.exp(logValue(...fact(N)));
  html('marketNow',`<h2>Текущие значения</h2>
    <span>Urals FOB <b>${fmt(N.urals)} $/барр.</b></span>
    <span>USD/RUB <b>${fmt(N.usdrub)} ₽</b></span>
    <span>ОФЗ 5 лет <b>${fmt(N.ofz5y)}%</b></span>
    <span class="spotFair">Fair value без усреднения Urals <span><strong>${money(fair)} п.</strong> ${tone(100*(fair/N.imoex-1))} к IMOEX</span></span>`);
}
function project(values=state.values){
  const years=state.h/12;
  const fair=Math.exp(logFair(values));
  const remaining=Math.exp(-S.reversion.gamma*21*state.h);
  const price=fair*(1+N.dev_pct/100*remaining);
  const change=(price/N.imoex-1)*100;
  const div=state.divs&&D.dps!=null?D.dps/N.imoex*100*years:0;
  const initial=1+N.ofz5y/100, rate=values[2];
  const bond=100*((state.repr?initial**5/(1+rate/100)**(5-years):initial**years)-1);
  return {fair,price,change,div,ret:change+div,bond,diff:change+div-bond,remaining};
}
function active(){return rows().findIndex(r=>fact(r).every((n,i)=>Math.abs(n-state.values[i])<1e-8))}
const rowTitle=()=>rows()[active()]?.name||'Свой сценарий';
function bindInputs(){
  html('horizon',H.map(n=>`<button data-h="${n}">${n}М</button>`).join(''));
  html('presets',S.presets[6].map((r,i)=>`<button data-preset="${i}">${r.name}</button>`).join(''));
  html('sliders',fields.map((k,i)=>`<div><div class="row"><label for="num${i}">${names[i]}</label><input id="num${i}" type="number" step="any" min="${limits[i][0]}" max="${limits[i][1]}"></div>
  <input type="range" id="range${i}" aria-label="${names[i]}" min="${limits[i][0]}" max="${limits[i][1]}" step="0.01"></div>`).join(''));
  html('weights',S.presets[6].map((r,i)=>`<label>${r.name}<span><input type="number" min="0" max="100" step="any" id="w${i}"> %</span></label>`).join(''));
  fields.forEach((k,i)=>{
    const range=$('range'+i), n=$('num'+i);
    range.oninput=()=>{state.values[i]=range.valueAsNumber;refresh()};
    n.oninput=()=>{if(valid(n.valueAsNumber,i)){state.values[i]=n.valueAsNumber;refresh()}};
    n.onchange=()=>{if(!valid(n.valueAsNumber,i))notify(`Допустимое значение от ${limits[i][0]} до ${limits[i][1]}`);n.value=+state.values[i].toFixed(4)};
  });
  S.presets[6].forEach((r,i)=>{
    const w=$('w'+i);
    w.oninput=()=>{if(w.validity.valid&&w.value!=='')state.w[i]=w.valueAsNumber;weighted()};
    w.onchange=()=>{w.value=state.w[i];weighted()};
  });
  for(const key of ['divs','repr'])$(key).onchange=e=>{state[key]=e.target.checked;refresh()};
  $('reset').onclick=()=>{state=defaultState();refresh(true)};
  $('goal').oninput=inverse;
  // Manual corrections of a report preset; 'change' keeps focus while typing.
  $('compare').addEventListener('change',ev=>{
    const el=ev.target.closest('[data-edit]');
    if(!el)return;
    const [i,j]=el.dataset.edit.split(',').map(Number), v=el.valueAsNumber;
    if(!valid(v,j)){notify(`Допустимое значение от ${limits[j][0]} до ${limits[j][1]}`);refresh();return}
    const was=active(), row=fact(rows()[i]), col=rows()[i].column;
    row[j]=v;
    (state.edits[col]??={})[i]=row;
    if(was===i)state.values=[...row];
    refresh();
  });
  document.querySelectorAll('#targets button').forEach(b=>b.onclick=()=>{$('goal').value=b.textContent;inverse()});
  document.addEventListener('click',ev=>{
    const button=ev.target.closest('button');
    if(!button)return;
    const d=button.dataset;
    if(d.tab)changeTab(d.tab);
    // A selected preset follows the horizon: the same scenario is taken from the matching report column.
    if(d.h){const i=active();state.h=+d.h;if(i>=0)state.values=fact(rows()[i]);refresh(true)}
    if(d.preset!=null){state.values=fact(rows()[+d.preset]);refresh()}
    if(d.resetEdits!=null){const i=active();state.edits={};if(i>=0)state.values=fact(rows()[i]);refresh();notify('Восстановлены значения отчёта')}
    if(d.heat){const [oil,rate]=d.heat.split(',').map(Number);state.values=[oil,state.values[1],rate];refresh();notify(`Сценарий рассчитан · ${pct(project().ret)}`)}
    if(d.solve!=null){state.values[+d.solve]=+d.value;refresh();notify(`Цель · ${money(project().price)} п.`)}
  });
  $('save').onclick=()=>{try{localStorage.setItem('imoex-scenario-v4',JSON.stringify(state));$('restore').disabled=false;notify('Сценарий сохранён в этом браузере')}catch{notify('Сохранение недоступно. Скопируйте ссылку.') }};
  try{$('restore').disabled=!localStorage.getItem('imoex-scenario-v4')}catch{}
  $('restore').onclick=()=>{try{state=decode(localStorage.getItem('imoex-scenario-v4'));refresh(true)}catch{notify('Сценарий недоступен')}};
  $('theme').onclick=()=>{
    const el=document.documentElement;
    el.dataset.theme=el.dataset.theme==='dark'?'light':'dark';
    try{localStorage.setItem('ix-theme',el.dataset.theme)}catch{}
  };
  $('toOil').onclick=e=>{e.preventDefault();$('urals').scrollIntoView()};
  $('sourcesBtn').onclick=()=>$('sources').scrollIntoView();
  $('more').onclick=()=>changeTab(tab==='overview'?'scenarios':'overview');
  $('share').onclick=async()=>{
    const link=location.href.split('#')[0]+'#'+new URLSearchParams({tab,s:JSON.stringify(state)});
    try{await navigator.clipboard.writeText(link);notify('Ссылка скопирована. Расчёт обновится с рынком.')}
    catch{$('shareURL').value=link;$('shareDialog').showModal();$('shareURL').select()}
  };
}
function mark(button,on){button.classList.toggle('active',on);button.setAttribute('aria-pressed',String(on))}
function sync(){
  document.querySelectorAll('[data-h]').forEach(b=>mark(b,+b.dataset.h===state.h));
  document.querySelectorAll('#presets button').forEach((b,i)=>mark(b,i===active()));
  state.values.forEach((n,i)=>{
    if(document.activeElement!==$('num'+i))$('num'+i).value=+n.toFixed(4);
    $('range'+i).value=n;
  });
  state.w.forEach((v,i)=>{if(document.activeElement!==$('w'+i))$('w'+i).value=v});
  if(D.dps==null){state.divs=false;$('divs').disabled=true}
  for(const key of ['divs','repr'])$(key).checked=state[key];
}
function overview(){
  const p=project(), v=D.validation[state.h];
  const [lo,hi]=v.range.map(x=>money(x*p.price));
  const chg=(N.imoex/D.daily.at(-2)[1]-1)*100;
  html('metrics',metric('IMOEX сейчас',fmt(N.imoex),tone(chg)+' за сессию')+
    metric(`Прогноз · ${state.h} мес.`,money(p.price)+' п.',rowTitle()+' · '+pct(p.change),true)+
    metric('Fair value сценария',money(p.fair)+' п.',pct((p.fair/N.imoex-1)*100)+' к текущему индексу<br>Urals в расчёте '+fmt(scenarioOil(state.values[0]))+' $/барр.')+
    metric('Доходность акций минус доходность ОФЗ',tone(p.diff,pp(p.diff)),
      `<span class="return-pair"><span>Акции ${pct(p.ret)}</span><span>ОФЗ ${pct(p.bond)}</span></span>`+
      `Прогноз за ${state.h} мес. · ${state.divs?'с дивидендами':'без дивидендов'}${state.repr?' · с переоценкой ОФЗ':''}`));
  html('breakdown',`<div class="row"><span>Акции ${state.divs?'с дивидендами':'без дивидендов'}</span>${tone(p.ret)}</div>
  <div class="row"><span>ОФЗ ${state.repr?'с переоценкой':'без переоценки'}</span>${tone(p.bond)}</div>`+
    (state.divs?`<p>Вклад дивидендов ${pp(p.div)}. Годовой прогноз дивидендов распределён равномерно${state.h>12?', второй год повторяет первый':''}.</p>`:'')+
    (state.repr?'<p>Бескупонная облигация на 5 лет. Новая ставка применяется к оставшемуся сроку.</p>':''));
  html('rangeInfo',`<div class="row"><b>Диапазон по прошлым ошибкам</b><strong>${lo} – ${hi} п.</strong></div>
    <p>10-й и 90-й процентили по ${v.n} расчётам «Статус-кво» на ${state.h} мес. Это ориентир разброса, без гарантии покрытия выбранного сценария.</p>`);
  const R=rows(), prices=R.map(r=>project(fact(r)));
  const max=Math.max(1,...prices.map(q=>Math.abs(q.ret)));
  const tableRows=prices.map((q,i)=>{
    const w=Math.abs(q.ret)*49/max;
    const r=R[i], cell=(j,val,title='')=>i<3?`<input class="cell" type="number" step="any" data-edit="${i},${j}" value="${+val.toFixed(2)}" aria-label="${r.name}: ${names[j]}"${title?` title="${title}"`:''}>`:fmt(val);
    return [`<button class="link" data-preset="${i}">${r.name}</button>${r.edited?' <small class="warn">изменён</small>':''}`,cell(0,r.urals),cell(1,r.usdrub),
      cell(2,r.ofz5y,r.ofz10y==null?'':`ОФЗ 10 лет по отчёту ${fmt(r.ofz10y)}% − спред ${fmt(S.spread.value)} п.п.`)+(i<3?'':'%'),money(q.price),
      `<div class="bar ${color(q.ret)}"><span><i style="left:${q.ret<0?50-w:50}%;width:${w}%"></i></span>${tone(q.ret)}</div>`,pct(q.bond),tone(q.diff,pp(q.diff))];
  });
  text('scope',`${state.h} мес. · ${state.divs?'с дивидендами':'ценовой индекс'}`);
  html('compare',table(['Сценарий','Urals, $','USD/RUB','ОФЗ 5 лет, %','IMOEX','Акции','ОФЗ','Акции − ОФЗ'],tableRows,active())+
    `<p>Сценарии — прогноз из отчёта, столбец ${[...new Set(R.slice(0,3).map(r=>r.column))].join(' / ')} для горизонта ${state.h} мес. ОФЗ 5 лет = прогноз ОФЗ 10 лет минус текущий спред 10–5 лет ${fmt(S.spread.value)} п.п. (${S.spread.source}, ${date(S.spread.date)}). Значения можно изменить в таблице.${Object.keys(state.edits).length?' <button class="link" data-reset-edits>Вернуть значения отчёта</button>':''}</p>`);
  weighted();
  const a=N.fair, dev=N.dev_pct;
  const pc=100*D.daily.filter(r=>r[9]<=dev/100+1e-6).length/D.daily.length;
  html('value',`<h2>Оценка на текущую дату</h2>${line('Равновесный уровень',money(a)+' п.')}${line('Отклонение индекса',pct(dev))}${line('Исторический перцентиль',fmt(pc,1)+'%')}${line('Закрытие отклонения за '+state.h+' мес.',fmt((1-p.remaining)*100,1)+'%')}
  <p>В ${fmt(pc,1)}% наблюдений с ${date(D.daily[0][0])} отклонение было таким же или ниже. Коэффициенты оценены на всей истории.</p>`);
  html('weekly','<h2>Изменение равновесной оценки</h2>'+table(['За период','Urals, $','USD/RUB','ОФЗ','Всего'],[5,21].map(n=>{
    const r=D.daily.at(-n-1),oil=KOIL*Math.log(ma/r[6]),fx=KFX*Math.log(current[4]/r[4]),rate=KRATE*(current[5]-r[5]),sum=oil+fx+rate;
    const k=100*(sum?Math.expm1(sum)/sum:1);
    return [n+' сессий',pp(oil*k),pp(fx*k),pp(rate*k),tone(Math.expm1(sum)*100)];
  }))+'<p>Вклад средней цены Urals, курса и ставки при неизменных коэффициентах. Изменение рыночного индекса за те же периоды — '+[5,21].map(n=>pct((N.imoex/D.daily.at(-n-1)[1]-1)*100)).join(' и ')+'.</p>');
}
function weighted(){
  const sum=state.w.reduce((a,b)=>a+b,0);
  if(state.w.some((_,i)=>!$('w'+i).validity.valid||$('w'+i).value==='')||Math.abs(sum-100)>.00001){
    html('weighted',`<span class="warn" role="alert">Укажите веса от 0 до 100%. Их сумма должна равняться 100% (сейчас ${fmt(sum,1)}%).</span>`);return;
  }
  const v=rows().map(r=>project(fact(r)));
  const avg=key=>v.reduce((s,p,i)=>s+p[key]*state.w[i]/100,0);
  html('weighted',`<div class="row"><b>По заданным весам</b><span>Акции ${tone(avg('ret'))}</span><span>ОФЗ ${tone(avg('bond'))}</span><span>Акции − ОФЗ ${tone(avg('diff'),pp(avg('diff')))}</span></div>
  <p>Веса сценариев можно изменить. Сумма должна равняться 100%. Ручное изменение факторов создаёт отдельный сценарий и сохраняет четыре исходных варианта.</p>`);
}
function scenarios(){
  text('heatCaption',`Ожидаемая доходность IMOEX за ${state.h} мес., %, ${state.divs?'с дивидендами':'без дивидендов'}. Строки — цена Urals, $/барр.; столбцы — доходность ОФЗ 5 лет, %, шаг 1 п.п., в центре ставка выбранного сценария. USD/RUB фиксирован на ${fmt(state.values[1])}. Выберите ячейку, чтобы применить её параметры.`);
  const mid=state.values[2], rates=[-3,-2,-1,0,1,2,3].map(d=>mid+d).filter(r=>r>=0);
  const oils=[35,45,55,65,75,85,95];
  const head=`<tr><th rowspan="2" class="corner">Urals, $ ↓</th><th colspan="${rates.length}">ОФЗ 5 лет, % →</th></tr>`+
    `<tr>${rates.map(r=>`<th class="${r===mid?'now':''}">${fmt(r)}${r===mid?'<br><small>сценарий</small>':''}</th>`).join('')}</tr>`;
  const body=oils.map(oil=>`<tr><th>${oil}</th>${rates.map(rate=>{
    const v=project([oil,state.values[1],rate]).ret;
    return `<td><button data-heat="${oil},${rate}" aria-label="Urals ${oil} $, ОФЗ 5 лет ${fmt(rate)}%, доходность ${pct(v,1)}" style="background:color-mix(in srgb,var(--${color(v)}) ${Math.min(38,5+Math.abs(v))}%,var(--card))">${signed(v,1)}</button></td>`;
  }).join('')}</tr>`).join('');
  html('heat',`<div class="scroll"><table><thead>${head}</thead><tbody>${body}</tbody></table></div>`);
  // Contribution of each factor to the move from today's fair value to the scenario fair value.
  const [br,fx,rate]=state.values, now=[current[3],current[4],current[5]];
  const parts=[KOIL*(Math.log((ma+br)/2)-Math.log(ma)),KFX*(Math.log(fx)-Math.log(now[1])),KRATE*(rate-now[2])];
  const sum=parts.reduce((a,b)=>a+b,0), k=100*(sum?Math.expm1(sum)/sum:1);
  html('modelDiff','<h2>Вклад факторов в сценарий</h2>'+table(['Фактор','Сейчас','Сценарий','Вклад в fair value'],
    [['Urals, $',fmt(now[0]),fmt(br),pp(parts[0]*k)],['USD/RUB',fmt(now[1]),fmt(fx),pp(parts[1]*k)],['ОФЗ 5 лет, %',fmt(now[2]),fmt(rate),pp(parts[2]*k)],
     ['Итого','','',tone(Math.expm1(sum)*100)]])+
    `<p>Изменение fair value относительно текущего: Urals +10% — ${pct(100*Math.expm1(KOIL*Math.log(1.1)),1)} при полном переходе средней за 63 сессии, USD/RUB +10% — ${pct(100*Math.expm1(KFX*Math.log(1.1)),1)}, ОФЗ +1 п.п. — ${pct(100*Math.expm1(KRATE),1)}. В сценарии для Urals берётся полусумма текущей средней и заданной цены.</p>`);
  inverse();
}
function inverse(){
  const goal=$('goal').valueAsNumber;
  document.querySelectorAll('#targets button').forEach(b=>mark(b,+b.textContent===goal));
  if(!$('goal').validity.valid||!Number.isFinite(goal)){text('inverse','Укажите цель от 1 до 20 000 пунктов.');return}
  const [br,fx,rate]=state.values;
  const p=project();
  const required=x=>Math.log(x*p.fair/p.price);
  // Solve the fair value equation for one factor, keeping the other two at the scenario values.
  const oilTerm=K0+KFX*Math.log(fx)+KRATE*rate, fxTerm=K0+KOIL*Math.log((ma+br)/2)+KRATE*rate;
  const oil=x=>2*Math.exp((required(x)-oilTerm)/KOIL)-ma;
  const values=[oil(goal),Math.exp((required(goal)-fxTerm)/KFX),(required(goal)-fxTerm+KRATE*rate-KFX*Math.log(fx))/KRATE];
  const parity=N.imoex*(1+(p.bond-p.div)/100);
  html('inverse',values.map((v,i)=>line(names[i],valid(v,i)?`<button class="link" data-solve="${i}" data-value="${v}">${fmt(v)} →</button>`:'Вне диапазона')).join('')+
    line('Равенство доходности акций и ОФЗ',money(parity)+' п.')+
    `<p>При выбранной ставке и курсе для равенства доходностей ${oil(parity)>0?'нужен Urals около $'+fmt(oil(parity)):'нет решения с положительной ценой Urals'}. Для расчёта цели дивиденды не входят в уровень индекса.</p>`);
}

// Responsive, dependency-free series. Cursor and keyboard use the same observation index.
const plots=new Map(), periods=new Map(), colors=['--blue','--up','--third','--warn','--down'];
const lastDate=arr=>arr.at(-1)[0];
function chart(id,title,source,series,unit='',initial=12,tail=''){
  const host=$(id);
  if(plots.has(id))plots.get(id).disconnect();
  const validRows=source.filter(r=>series.some(s=>Number.isFinite(r[s[0]])));
  if(!validRows.length){html(id,`<h2>${title}</h2><p>Нет наблюдений</p>`);return}
  const data=validRows.map(r=>[r[0],...series.map(([i,_,k=1])=>r[i]==null?null:r[i]*k)]);
  let span=periods.get(id)??initial, show=series.map(()=>true);
  const options=[[1,'1М'],[3,'3М'],[6,'6М'],[12,'1Г'],[60,'5Л'],[0,'Всё']];
  host.innerHTML=`<h2>${title}</h2><div class="chart">
    <div class="row"><small>${unit}</small><div class="seg">${options.map(([n,v])=>`<button data-n="${n}">${v}</button>`).join('')}</div></div>
    <div class="legend">${series.map((s,i)=>`<button aria-pressed="true"><i style="background:var(${colors[i]})"></i>${s[1]}</button>`).join('')}</div>
    <div class="plot" tabindex="0" role="group" aria-label="${title}. Стрелками влево и вправо можно выбрать дату."></div>
    <div class="tip" aria-live="polite"></div></div>${tail}`;
  const graph=host.querySelector('.plot'), tip=host.querySelector('.tip');
  const buttons=host.querySelectorAll('[data-n]');
  let points=[],cursor=-1,x,loX,hiX;
  function highlight(j){
    cursor=Math.max(0,Math.min(points.length-1,j));
    const r=points[cursor];
    const cross=graph.querySelector('.cross');
    if(cross)cross.setAttribute('transform',`translate(${x(cursor)},0)`);
    tip.innerHTML=`<span>${date(r[0])}</span>`+series.map(([_,name],i)=>show[i]?`<span>${name} <b>${fmt(r[i+1])}</b></span>`:'').join('');
  }
  function draw(){
    const w=graph.clientWidth,h=graph.clientHeight;
    if(!w||!h)return;
    const min=new Date(lastDate(data));min.setUTCMonth(min.getUTCMonth()-span);
    points=span?data.filter(r=>r[0]>=min.toISOString().slice(0,10)):data;
    if(!points.length)points=data.slice(-1);
    buttons.forEach(b=>mark(b,+b.dataset.n===span));
    const values=points.flatMap(r=>r.slice(1).filter((y,i)=>show[i]&&Number.isFinite(y)));
    if(!values.length){graph.innerHTML='<p>Нет данных за период</p>';tip.innerHTML='';return}
    const low=Math.min(...values),high=Math.max(...values);
    const step=(high-low||Math.abs(high)*.05||1)/4;
    const base=low-step*.33,top=high+step*.33;
    const digits=step<.1?2:step<2?1:0;
    loX=Math.max(39,...[low,high].map(v=>fmt(v,digits).length*7+10));hiX=w-8;
    x=i=>loX+(hiX-loX)*i/Math.max(1,points.length-1);
    const y=v=>9+(h-36)*(top-v)/(top-base);
    let svg='';
    for(let i=0;i<5;i++){
      const n=low===high?base+(top-base)*i/4:low+i*step;
      svg+=`<path stroke="var(--line)" d="M${loX} ${y(n)}H${hiX}"/><text x="${loX-7}" y="${y(n)+4}" text-anchor="end">${fmt(n,digits)}</text>`;
    }
    const ticks=Math.min(points.length-1,w<460?2:4);
    for(let i=0;i<=ticks;i++){
      const j=Math.round(i*(points.length-1)/(ticks||1));
      svg+=`<text y="${h-3}" x="${x(j)}" text-anchor="${!i?'start':i===ticks?'end':'middle'}">${date(points[j][0]).slice(0,6)+points[j][0].slice(2,4)}</text>`;
    }
    series.forEach((s,i)=>{
      if(!show[i])return;
      let path='',move=true;
      points.forEach((r,j)=>{
        const v=r[i+1];
        if(!Number.isFinite(v)){move=true;return}
        path+=(move?'M':'L')+x(j).toFixed(1)+' '+y(v).toFixed(1);
        move=false;
      });
      const end=points.at(-1)[i+1];
      svg+=`<path fill="none" stroke="var(${colors[i]})" stroke-width="${i?1.8:2.1}" stroke-linejoin="round" d="${path}"/>`;
      if(Number.isFinite(end))svg+=`<circle cx="${hiX}" cy="${y(end)}" r="3" fill="var(${colors[i]})"/>`;
    });
    graph.innerHTML=`<svg aria-hidden="true">${svg}<path class="cross" stroke="var(--muted)" stroke-dasharray="3,4" opacity=".55" d="M0 5V${h-24}"/></svg>`;
    highlight(points.length-1);
  }
  buttons.forEach(b=>b.onclick=()=>{span=+b.dataset.n;periods.set(id,span);draw()});
  host.querySelectorAll('.legend button').forEach((b,i)=>b.onclick=()=>{
    if(show[i]&&show.filter(Boolean).length===1)return;
    show[i]=!show[i];b.classList.toggle('off',!show[i]);b.setAttribute('aria-pressed',String(show[i]));draw();
  });
  graph.onpointermove=graph.onpointerdown=e=>{
    if(points.length&&graph.querySelector('.cross'))highlight(Math.round((e.clientX-graph.getBoundingClientRect().left-loX)/(hiX-loX)*(points.length-1)));
  };
  graph.onpointerleave=e=>{if(e.pointerType==='mouse'&&points.length)highlight(points.length-1)};
  graph.onkeydown=e=>{if(points.length&&['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();highlight(cursor+(e.key==='ArrowRight'?1:-1))}};
  const observer=new ResizeObserver(draw);observer.observe(graph);plots.set(id,observer);draw();
}
function mainChart(){
  chart('overviewChart','Индекс и равновесная оценка',D.daily,[[1,'IMOEX'],[2,'Fair value · средняя Urals за 63 сессии']],'Пункты',12,'<hr><div id="rangeInfo"></div>');
}
function drivers(){
  const erp=lastERP;
  html('fundamentals',metric('Прогноз прибыли NTM',fmt(erp[1]),'Пункты индекса')+
    metric('P/E NTM',fmt(erp[2])+'×','На '+date(erp[0]))+
    metric('Премия за риск',fmt(100*erp[3])+'%','Прибыль / индекс − ОФЗ')+
    metric('Дивиденды NTM',erp[5]==null?'—':fmt(100*erp[5])+'%',erp[4]==null?'Нет прогноза':fmt(erp[4])+' п. по данным ERP'));
  chart('oilChart','Urals FOB',D.daily,[[3,'Urals · TankerMap, до 2024 — МЭР'],[6,'Средняя за 63 сессии · фактор модели']],'$ за баррель');
  chart('ratesChart','Доходность ОФЗ',D.daily,[[5,'ОФЗ 5 лет']],'Годовых, %');
  chart('fxChart','Курс доллара',D.daily,[[4,'USD/RUB']],'Рублей за доллар');
  chart('brentChart','Brent и Urals',D.daily,[[7,'Brent · FORTS'],[3,'Urals FOB']],'$ за баррель · разница — дисконт Urals');
  chart('peChart','Мультипликатор P/E',D.erp,[[2,'P/E NTM']],'Цена / прогноз прибыли',0);
  chart('devChart','Отклонение от fair value',D.daily,[[9,'Отклонение',100]],'Проценты',60);
  chart('epsChart','Прогнозы на 12 месяцев',D.erp,[[1,'Прибыль'],[4,'Дивиденды']],'Пункты · ERP',0);
  chart('erpChart','Оценка акций',D.erp,[[3,'Премия за риск',100],[5,'Дивдоходность',100]],'Проценты · ERP',0);
  const spot=D.market.spot;
  if(spot)chart('oilSpot','Нефтяной дисконт',spot,[[3,'Brent спот − Urals']],'$ за баррель');
  else html('oilSpot',`<h2>Спот и дисконт Urals</h2><p>В модели используется Urals FOB (TankerMap, до 2024 года — официальная месячная цена). Ниже можно сравнить спотовые цены вручную.</p>
    <div class="row"><label>Brent, $ <input type="number" step="any" id="spotB" placeholder="Спот"></label><label>Urals, $ <input type="number" step="any" id="spotU" placeholder="Спот"></label></div><div id="spotOut"></div><p>Введённые цены используются только для расчёта дисконта в браузере.</p>`);
  if(!spot){
    const show=()=>{const b=$('spotB').valueAsNumber,u=$('spotU').valueAsNumber;
    html('spotOut',b>0&&u>0?line('Дисконт Urals',fmt(b-u)+' $ · '+fmt(100*(1-u/b))+'%'):'')};
    $('spotB').oninput=$('spotU').oninput=show;
  }
  const inf=D.market.inflation?.at(-1);
  html('inflation',`<h2>Реальная ставка</h2><p>ОФЗ 5 лет · ${fmt(N.ofz5y)}% годовых. ${inf?'Последнее наблюдение '+date(inf[0])+'.':'Введите среднегодовые ожидания на пять лет.'}</p>
   <div class="line"><label for="infl">Ожидаемая инфляция, %</label><input id="infl" type="number" step="any" min="-50" max="100" placeholder="%" value="${inf?.[1]??''}"></div><div id="real"></div><p>Расчёт по формуле Фишера. Ручное допущение не меняет прогноз IMOEX.</p>`);
  $('infl').oninput=()=>{const i=$('infl').valueAsNumber;html('real',Number.isFinite(i)&&$('infl').validity.valid?line('Реальная доходность',pct(100*((1+N.ofz5y/100)/(1+i/100)-1))):'')};
  $('infl').oninput();
  const d=D.decomp.at(-1);
  chart('contributions','Вклад прибыли и переоценки',D.decomp,[[1,'IMOEX'],[2,'Прибыль'],[3,'P/E']],'Накопленно с '+G.decomp_from+', п.п.',0,
    table(['Компонент','Вклад, п.п.'],['Индекс','Прибыль','P/E всего','В т. ч. ставка','Геополитика','Остаток модели'].map((s,i)=>[s,signed(d[i+1])]))+
    '<p>Изменения прибыли и P/E складываются в доходность индекса. Вклад ставки и геофактора оценён недельной регрессией P/E. В остатке собраны прочие изменения, включая шум. При отсутствии новой оценки EPS переносится последняя доступная.</p>');
}
function geoView(){
  html('geoStats',metric('Перемирие за 12 мес.',fmt(G.last_p12*100,1)+'%','Polymarket · '+G.last_date)+
   metric('За четыре недели',G.p12_change_4w_pp==null?'—':signed(G.p12_change_4w_pp,1)+' п.п.',G.last_n_mkts+' рынков')+
   metric('IMOEX при +10 п.п.',pct(G.effect_10pp_pct),'Недельная связь · t = '+fmt(G.coefficients.d_p12.t))+
   metric('Встреча лидеров',fmt(100*G.last_k12,1)+'%','Kalshi · '+G.last_k12_date));
  chart('geoChart','Оценки участников рынка',D.geo,[[1,'Перемирие · Polymarket',100],[2,'Встреча · Kalshi',100]],'Горизонт 12 месяцев, %',0,
    '<p>Контракты описывают разные события. В мае 2026 года изменилось определение перемирия. Ряд Kalshi приведён к 12 месяцам при постоянной интенсивности события.</p>');
  chart('geoIndex','Индекс за период наблюдения',D.daily.filter(r=>r[0]>=D.geo[0][0]),[[1,'IMOEX']],'Пункты',0);
  html('geoYears','<h2>Устойчивость по годам</h2>'+table(['Год','Недель','Корреляция','При +10 п.п.','t'],G.by_year.map(r=>[r.year,r.n,fmt(r.corr),pct(100*Math.expm1(.1*r.beta)),fmt(r.t)])));
  const shock=$('shock');
  shock.max=Math.min(50,Math.floor(100*(1-G.last_p12)));
  shock.min=-Math.min(50,Math.floor(100*G.last_p12));
  shock.oninput=()=>{
    const v=+shock.value, r=Math.expm1(G.coefficients.d_p12.value*v/100);
    html('geoResult',line('Изменение',pp(v))+line('Новая вероятность',fmt(G.last_p12*100+v,1)+'%')+
      line('Оценка изменения IMOEX',tone(r,pct(100*r)+' · '+signed(N.imoex*r,0)+' п.'))+
      '<p>Связь при неизменных ставке и нефти. Этот расчёт не устанавливает причинность и не прибавляется к долгосрочному прогнозу.</p>');
  };shock.oninput();
  html('geoDetail','<h2>Сравнение геополитических индикаторов</h2>'+table(['Фактор','Недель','R² без фактора','R² с ним','R² после 2025'],G.comparison.map(r=>[r.label,r.n,fmt(r.r2_base,3),fmt(r.r2,3),fmt(r.r2_oos_2026,3)]))+
  '<p>Недельная регрессия изменения индекса на одновременные изменения ОФЗ, рублёвой цены Brent и вероятности события. Для последнего столбца коэффициенты оценены на наблюдениях до 31.12.2025. Состав недель различается. Это проверка объясняющей силы.</p>');
}
function quality(){
  const h=state.h,v=D.validation[h], day=D.model.walkforward_1d;
  html('testSummary',`<h2>Проверка прогнозов</h2><p>Переоценка каждые пять торговых сессий на истории по дату расчёта включительно. В сценарии «Статус-кво» цены факторов сохраняются. Для сравнения взят неизменный индекс.</p>`+
    table(['Горизонт','Расчётов','Верный знак','Ошибка модели, п.п.','Без изменения, п.п.','R² вне выборки'],H.map(n=>{
      const r=D.validation[n];return [n+' мес.',r.n,fmt(r.hit,1)+'%',fmt(r.mae),fmt(r.naive),tone(100*r.r2,pct(100*r.r2,1))];
    }),H.indexOf(h))+`<p>Средняя абсолютная ошибка доходности на ${h} мес. ${v.mae<v.naive?'меньше':'больше'} на ${fmt(Math.abs(v.mae-v.naive))} п.п. Период с ${date(v.first)} по ${date(v.last)}. R² вне выборки — доля квадратичной ошибки прогноза «без изменения», которую устраняет модель; отрицательное значение означает, что модель хуже. Окна перекрываются, поэтому оценки зависимы: независимых периодов на этом горизонте около ${fmt(v.n*5/21/h,0)}. История котировок может содержать поздние исправления.</p>`);
  chart('testChart','Прогноз и факт на дату исполнения',v.rows.map(([from,to,start,target,actual])=>[to,target,actual,start]),[[2,'Факт'],[1,'Прогноз'],[3,'Без изменения']],'Пункты · '+h+' мес.',0,
    '<details><summary>Посмотреть последние 12 расчётов</summary>'+table(['Расчёт','Проверка','Начало','Прогноз','Факт'],v.rows.slice(-12).reverse().map(r=>[date(r[0]),date(r[1]),...r.slice(2).map(money)]))+'</details>');
  const book=D.archive.filter(r=>r[2]===h);
  html('history','<h2>Архив опубликованных сценариев</h2><p>Сохраняется первый выпуск на дату торгов. Последующие обновления котировок могут менять текущий расчёт. Факт появится через '+h*21+' сессий. Изначальные цели остаются без изменений.</p>'+
    (book.length?table(['Выпуск, МСК','Сценарий','Индекс','Цель','Дата факта','Факт'],book.slice(-16).reverse().map(r=>[r[7],r[1],money(r[3]),money(r[4]),date(r[5]),r[6]===null?'Ожидается':money(r[6])])):'<p>Архив будет заполнен при следующей публикации.</p>')+
    '<p><a href="data/forecast_archive.csv" download>Все цели в CSV</a> · <a href="data/validation.csv" download>Ретроспективный тест в CSV</a></p>');
  const tests={eps_fwd:'Пересмотр EPS',erp:'Премия за риск',dy:'Дивдоходность',p12:'Геофактор',discount:'Дисконт Urals',real:'Реальная ставка'};
  html('newFactors','<h2>Проверка новых факторов</h2><p>Ошибка прогноза на месяц в п.п. Меньшее значение лучше.</p>'+
    table(['Фактор','Расчётов','Без него','С ним'],D.tests.map(([k,n,x,y])=>[tests[k],n,fmt(x),fmt(y)]))+
    '<p>Базовые переменные — изменения за 21 сессию индекса, средней цены Urals, курса и ставки. Для каждого фактора выбран общий ряд дат с базой. Использованы только завершённые периоды обучения. Ряды EPS и DPS из ERP восстановлены по ревизиям и могут учитывать поздние сведения. Тест исследовательский, автоматического включения факторов в прогноз нет.</p>');
  const strat={S4_long_thr3_rate_filter:'S4',BH_buy_hold:'Купить и держать',RF_ofz:'Ставка ОФЗ'};
  html('strategy','<h2>Стратегия S4</h2>'+line('Сигнал на следующую сессию',D.s4?'В индексе':'Вне индекса')+
    line('Отклонение на растущем окне',pct(D.s4Dev))+table(['Стратегия','Годовых','Макс. просадка'],D.strategies.filter(r=>strat[r.strategy]).map(r=>[strat[r.strategy],pct(r.CAGR_pct),pct(r.max_drawdown_pct)]))+
    `<p>С ${date(D.startStrategy)}. Условие входа — индекс ниже оценки более чем на 3%, рост ОФЗ за 20 сессий не больше 0,5 п.п. Вне позиции начисляется ставка ОФЗ без переоценки. Комиссия 0,05% за сторону. Дивиденды не включены.</p>`);
  const mc=D.model.model.coefficients, co=D.model.cointegration;
  html('method',`<h2>Как устроена модель</h2>
  <h3>Справедливая стоимость</h3><p>Логарифм индекса зависит от трёх факторов с отдельными коэффициентами: логарифма средней цены Urals FOB в долларах за 63 сессии, логарифма курса USD/RUB и ставки ОФЗ 5 лет в процентах. Urals до 2024 года — официальная месячная цена Минэкономразвития (2014–2016 — Минфин), с января 2024 года — дневной FOB TankerMap с поправкой +1,12 $ к уровню официальной цены. Коэффициенты оценены на всей истории с 2014 года. Для сценария по нефти берётся полусумма текущей средней и заданной цены Urals; курс и ставка входят по значениям сценария.</p>`+
    table(['Фактор','Коэффициент','t-статистика','Смысл'],[['Константа',fmt(K0,4),fmt(mc.const.t,1),'—'],
      ['ln Urals, $',fmt(KOIL,4),fmt(mc.log_urals_ma3m.t,1),'+1% Urals → '+pct(KOIL,2)],
      ['ln USD/RUB',fmt(KFX,4),fmt(mc.log_usdrub.t,1),'+1% курса → '+pct(KFX,2)],
      ['ОФЗ 5 лет',fmt(KRATE,4),fmt(mc.ofz5y.t,1),'+1 п.п. → '+pct(100*Math.expm1(KRATE),1)]])+
    `<p>R² на уровнях ${fmt(D.model.model.r_squared,3)}. Тест Энгла–Грейнджера на коинтеграцию (устойчивую долгосрочную связь индекса и факторов): статистика ${fmt(co.stat,2)}, p-value ${fmt(co.p_value,3)}. t-статистики рассчитаны с поправкой Newey–West.</p>`+
    `<h3>Возврат к равновесию</h3><p>Текущее относительное отклонение умножается на exp(−γ × число сессий). Скорость γ = ${fmt(S.reversion.gamma,5)}. Полураспад — ${money(S.reversion.half_life_days)} сессий. Месяц принят равным 21 сессии. Доходность акций определяется относительно текущего IMOEX.</p>
    <h3>Отдельная однодневная проверка ECM</h3><p>С ${date(day.test_start)} по ${date(day.test_end)} · ${day.n_test} дней. Для следующего дня изменения факторов приняты нулевыми. Знак угадан в ${fmt(100*day.direction_hit_rate_ecm,1)}% случаев. Среднеквадратичная ошибка логарифма индекса ${fmt(day.rmse_log_ecm,5)} против ${fmt(day.rmse_log_random_walk,5)} при неизменной цене.</p>
    <h3>Ориентир ОФЗ</h3><p>При постоянной ставке используется эффективная доходность за выбранный период. При переоценке рассчитывается продажа пятилетней бескупонной облигации по заданной доходности на оставшийся срок. Кривая принята плоской. Налоги, издержки и реинвестирование дивидендов в сценариях не учтены.</p>`);
}
function sources(){
  text('asof','На '+date(N.date));$('sourcesBtn').title='Сборка '+D.built+' МСК · к источникам';
  text('stamp','Сборка '+D.built+' МСК');
  const stale=v=>Date.parse(N.date)-Date.parse(v)>3*86400000;
  html('fresh',Object.entries(D.sources).map(([k,v])=>line(k,`<span class="${stale(v)?'warn':''}">${date(v)}</span>`)).join(''));
  const delayed=Object.keys(D.sources).filter(k=>stale(D.sources[k]));
  const late=Date.now()-Date.parse(N.date)>4*86400000;
  if(delayed.length||late||D.warnings)$('dot').style.background='var(--warn)';
  if(late||D.warnings||delayed.some(k=>k.match(/Urals|USD|ОФЗ/))){
    $('warning').hidden=false;text('warning',[late?'Последнему наблюдению IMOEX больше трёх дней.':'',D.warnings?'Часть источников недоступна, использован кэш.':'',delayed.length?'С задержкой свыше трёх дней — '+delayed.join(', ')+'.':''].filter(Boolean).join(' '));
  }
  html('feedNote',`<p>Биржевые котировки могут быть внутридневными. Если в дату расчёта нет нового значения фактора, используется последнее известное. Цветом отмечено отставание более трёх дней от IMOEX. Ревизия дивидендов от ${date(D.dpsDate)}. <a href="https://fred.stlouisfed.org/series/DCOILBRENTEU">Спотовый Brent · EIA через FRED ↗</a></p>`);
}
function changeTab(next,initial=false){
  tab=next;
  document.querySelectorAll('nav button').forEach(b=>mark(b,b.dataset.tab===tab));
  for(const key of Object.keys(titles))$(key).hidden=key!==tab;
  $('heatPanel').hidden=tab!=='scenarios';
  $('overviewChart').hidden=tab!=='overview';
  $('workspace').hidden=!['overview','scenarios'].includes(tab);
  document.querySelector('.toolbar').hidden=!['overview','scenarios','quality'].includes(tab);
  text('pageTitle',titles[tab]);text('more',tab==='overview'?'Все сценарии →':'К обзору →');
  if(tab==='drivers'&&!$('fundamentals').childElementCount){drivers();initOil()}
  if(tab==='geo'&&!$('geoStats').childElementCount)geoView();
  refresh(true);
  if(!initial)window.scrollTo(0,0);
}
function refresh(redraw=false){
  sync();
  if(tab==='quality'){quality();return}
  if(!$('workspace').hidden){
    if(redraw||!$('rangeInfo'))mainChart();
    overview();
    if(tab==='scenarios')scenarios();
  }
}
// Read only the two XML parts needed for the Argus export. No file uploads or third-party scripts.
async function parseArgus(file){
  if(file.size>8e6)throw Error('Размер файла превышает 8 МБ.');
  const bytes=new Uint8Array(await file.arrayBuffer()), dv=new DataView(bytes.buffer);
  const u32=n=>dv.getUint32(n,true),u16=n=>dv.getUint16(n,true);
  const decode=arr=>new TextDecoder().decode(arr);
  let e=bytes.length-22;
  while(e>=0&&u32(e)!==0x06054b50)e--;
  if(e<0)throw Error('Выберите исходный файл .xlsx');
  const files=new Map();
  for(let i=0,k=u32(e+16);i<u16(e+10);i++){
    if(u32(k)!==0x02014b50)throw Error('Повреждённый архив');
    const name=decode(bytes.subarray(k+46,k+46+u16(k+28)));
    files.set(name,k);k+=46+u16(k+28)+u16(k+30)+u16(k+32);
  }
  async function xml(name){
    const k=files.get(name);
    if(k==null||u32(k+24)>16e6)throw Error('Не найден лист Price History');
    const loc=u32(k+42),start=loc+30+u16(loc+26)+u16(loc+28);
    let src=bytes.slice(start,start+u32(k+20));
    if(u16(k+10)===8){
      const reader=new Blob([src]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
      const parts=[];let total=0;
      for(;;){
        const {done,value}=await reader.read();if(done)break;
        total+=value.length;
        if(total>16e6){await reader.cancel();throw Error('Слишком большой лист')}
        parts.push(value);
      }
      src=new Uint8Array(await new Blob(parts).arrayBuffer());
    }
    const doc=new DOMParser().parseFromString(decode(src),'application/xml');
    if(doc.querySelector('parsererror'))throw Error('Ошибка XML');
    return doc;
  }
  const strs=files.has('xl/sharedStrings.xml')?[...(await xml('xl/sharedStrings.xml')).querySelectorAll('si')].map(e=>e.textContent):[];
  const doc=await xml('xl/worksheets/sheet1.xml');
  const records=[...doc.querySelectorAll('sheetData row')].map(r=>{
    const values={};
    r.querySelectorAll('c').forEach(cell=>{
      const raw=cell.querySelector('v')?.textContent??cell.querySelector('is')?.textContent;
      values[cell.getAttribute('r').replace(/[0-9]/g,'')]=cell.getAttribute('t')==='s'?strs[+raw]:raw;
    });return values;
  });
  const [a,b]=records;
  if(!/Primorsk/i.test(a.B)||!/Novorossiysk/i.test(a.G)||!/India/i.test(a.L)||!['E','J','O'].every(k=>b[k]==='Price'))throw Error('Нужны три ряда Argus в порядке Приморск, Новороссийск, Индия.');
  const quotes=new Map();
  for(const v of records.slice(2)){
    if(!(+v.A>35000&&+v.A<80000))continue;
    const day=new Date((Math.floor(+v.A)-25569)*86400000).toISOString().slice(0,10);
    const q=[+v.E,+v.J,+v.O].map(n=>n>0&&n<1000?n:null);
    if(q.some(Number.isFinite))quotes.set(day,q);
  }
  if(!quotes.size)throw Error('Нет подходящих наблюдений');
  return [...quotes].sort((a,b)=>a[0].localeCompare(b[0]));
}
function oilBacktest(pairs){
  // Forecast 5 sessions, starting at least ten calendar days after the observed prices.
  const tests=[];
  for(const [d,br,u,diff] of pairs){
    const i=D.daily.findIndex(r=>Date.parse(r[0])>=Date.parse(d)+864000000);
    if(i<0||!D.daily[i+5])continue;
    tests.push([diff,(D.daily[i+5][1]/D.daily[i][1]-1)*100,i,i+5]);
  }
  const errors=[];
  for(const [x,y,t] of tests){
    const past=tests.filter(p=>p[3]<=t);
    if(past.length<60)continue;
    const mean=j=>past.reduce((a,p)=>a+p[j],0)/past.length;
    const a=mean(0),b=mean(1);
    const variance=past.reduce((s,p)=>s+(p[0]-a)**2,0);
    if(!variance)continue;
    const beta=past.reduce((s,p)=>s+(p[0]-a)*(p[1]-b),0)/variance;
    errors.push([Math.abs(y-b),Math.abs(y-(b+beta*(x-a)))]);
  }
  const avg=j=>errors.reduce((s,r)=>s+r[j],0)/errors.length;
  return {n:errors.length,base:avg(0),test:avg(1)};
}
function initOil(){
  const titles=['FOB Приморск','FOB Новороссийск','DAP Западная Индия'];
  const brent=new Map(D.market.brent);
  const load=$('argus');
  chart('weeklyOil','Спотовый Brent · EIA',D.market.brent,[[1,'Brent FOB']],'$ за баррель');
  load.onchange=async()=>{
    if(!load.files.length)return;
    try{
      const oil=await parseArgus(load.files[0]);
      html('basis','<div class="seg">'+titles.map((v,i)=>`<button data-base="${i}">${v}</button>`).join('')+'</div>');
      const draw=i=>{
        const pairs=oil.filter(([d,q])=>q[i]!=null&&brent.has(d)).map(([d,q])=>[d,brent.get(d),q[i],brent.get(d)-q[i]]);
        text('importStatus',`Дат в файле — ${oil.length}. Совпало с Brent по выбранному базису — ${pairs.length}.`);
        $('basis').querySelectorAll('button').forEach((b,j)=>mark(b,i===j));
        if(!pairs.length){text('weeklyOil','Нет общих дат');text('oilTest','');return}
        const last=pairs.at(-1),v=oilBacktest(pairs);
        chart('weeklyOil',titles[i],pairs,[[1,'Brent FOB'],[2,'Urals'],[3,'Разница']],'$ за баррель',12);
        html('oilTest',line('Разница Brent − Urals на '+date(last[0]),fmt(last[3])+' $')+
          line('Средняя разница за общий период',fmt(pairs.reduce((s,r)=>s+r[3],0)/pairs.length)+' $')+
          (v.n?line('Ошибка без разницы цен / с ней',fmt(v.base,3)+' / '+fmt(v.test,3)+' п.п.')+
            `<p>Горизонт — 5 сессий. Число проверенных прогнозов — ${v.n}. Сравниваются средняя прошлая доходность и линейная модель с разницей цен. Обучение от 60 завершённых наблюдений. После даты котировки заложена задержка 10 календарных дней, точное время публикации неизвестно.</p>`:'<p>Недостаточно данных для теста.</p>')+
          '<p>Базисы поставки различаются. Спотовая разница здесь используется отдельно от фьючерсной модели. Загрузка не меняет прогноз автоматически.</p>');
      };
      $('basis').querySelectorAll('button').forEach((b,i)=>b.onclick=()=>draw(i));draw(0);
    }catch(e){text('importStatus','Не удалось прочитать книгу. '+e.message);['basis','weeklyOil','oilTest'].forEach(id=>text(id,''))}
    load.value='';
  };
}
marketSnapshot();
bindInputs();
sources();
changeTab(tab,true);
