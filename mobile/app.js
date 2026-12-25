(() => {
  'use strict';
  const DIMS = ['position','valuation','roe','cash','growth','safety'];
  const LABELS = {position:'低位程度',valuation:'估值吸引力',roe:'盈利能力',cash:'利润含金量',growth:'成长性',safety:'财务安全'};
  const SHORT = {position:'低位',valuation:'估值',roe:'ROE',cash:'含金量',growth:'成长',safety:'安全'};
  const HINTS = {position:'距历史低位',valuation:'PE + PB',roe:'资本回报',cash:'扣非 + 现金流',growth:'营收 + 净利',safety:'低负债'};
  const STORE = 'lowPriceMobile.v1';
  const MA_TOPIC = 'lowprice-ma-62a6c1be0e76';
  const $ = id => document.getElementById(id);
  let payload = window.__STOCK_DATA__ || null;
  if (!payload) {
    try { payload = JSON.parse(localStorage.getItem('lowPriceMobile.lastData') || 'null'); } catch(e) {}
  }
  const defaults = payload ? payload.config.base_weights : {position:25,valuation:15,roe:15,cash:15,growth:20,safety:10};
  let state = {base:Object.assign({}, defaults), strength: payload ? payload.config.auto_strength : 1};
  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && saved.base && DIMS.every(k => Number.isFinite(saved.base[k]))) state = {base:saved.base,strength:Number.isFinite(saved.strength)?saved.strength:1};
  } catch(e) {}
  let query = '';
  let selected = null;
  let maPayload = window.__MA_DATA__ || null;
  if (!maPayload) { try { maPayload = JSON.parse(localStorage.getItem('lowPriceMobile.lastMa') || 'null'); } catch(e) {} }
  let maFilter = 'all';

  const fmt = (x,d=1) => (x===null || x===undefined || Number.isNaN(Number(x))) ? '—' : Number(x).toFixed(d);
  const clamp = (x,a,b) => Math.max(a,Math.min(b,x));
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const saveState = () => { try { localStorage.setItem(STORE, JSON.stringify(state)); } catch(e) {} };

  function effective() {
    const t = payload.regime.tilt;
    const s = clamp(Number(state.strength),0,1);
    const baseMult = {position:1+.20*t, valuation:1+.10*t, roe:1, cash:1+.30*t, growth:1-.30*t, safety:1+.30*t};
    const mult = {}; DIMS.forEach(k => mult[k] = 1 + s*(baseMult[k]-1));
    const raw = {}; let sum = 0;
    DIMS.forEach(k => { raw[k] = Math.max(0, Number(state.base[k])||0) * mult[k]; sum += raw[k]; });
    if (sum <= 0) { DIMS.forEach(k => { raw[k] = defaults[k]; sum += raw[k]; mult[k] = 1; }); }
    const eff = {}; DIMS.forEach(k => eff[k] = raw[k]/sum*100);
    return {mult, eff};
  }
  function totalColor(score) {
    const x = clamp((score-45)/40,0,1);
    const r = Math.round(52+(25-52)*x), g = Math.round(101+(102-101)*x), b = Math.round(83+(78-83)*x);
    return `rgb(${r},${g},${b})`;
  }
  function heat(score) { return `rgba(31,115,88,${(0.08+0.55*score/100).toFixed(3)})`; }
  function rankRecords() {
    const {eff} = effective();
    return payload.records.map(r => { let total=0; for(let i=0;i<6;i++) total += eff[DIMS[i]]*r.s[i]/100; return {r,total}; }).sort((a,b) => b.total-a.total || a.r.c.localeCompare(b.r.c));
  }
  function toast(msg) { const t=$('toast'); t.textContent=msg; t.classList.add('show'); clearTimeout(toast._t); toast._t=setTimeout(()=>t.classList.remove('show'),2200); }

  function renderHeader() {
    const d = payload.as_of || '';
    const parts = d.split('-');
    $('asOf').textContent = parts.length===3 ? `${Number(parts[1])}月${Number(parts[2])}日 · 收盘` : d;
    const ts = (payload.generated_at || '').split(' ');
    $('updatedAt').textContent = ts.length>1 ? `生成 ${ts[1].slice(0,5)}` : '每日评分';
    const asDate = new Date(d+'T00:00:00'); const now = new Date(); const today = new Date(now.getFullYear(),now.getMonth(),now.getDate());
    const ageDays = Math.round((today-asDate)/86400000);
    $('liveDot').classList.toggle('stale', ageDays>4 || ageDays<0);
    $('asOf').title = `数据生成于 ${payload.generated_at}`;
  }
  function renderMarket() {
    const reg = payload.regime;
    $('riskNum').textContent = fmt(reg.risk_score,1);
    $('regimeLabel').textContent = reg.label;
    $('needle').style.left = `${clamp(reg.risk_score,0,100)}%`;
    const t = reg.tilt;
    const dir = t>0.02 ? '市场偏弱：自动提高低位、现金质量、财务安全与估值权重，降低成长权重。' : (t<-0.02 ? '市场偏强：自动提高成长权重，降低防御维度权重。' : '市场中性：自动倾斜几乎不改变基准权重。');
    $('marketNote').innerHTML = `<b>${esc(reg.label)}</b>　${dir}`;
    let chips = '';
    if (reg.index_close!==undefined) chips += `<span class="mini-stat">沪深300 <b>${fmt(reg.index_close,2)}</b></span>`;
    if (reg.ma20!==undefined) chips += `<span class="mini-stat">MA20 <b>${fmt(reg.ma20,2)}</b></span>`;
    if (reg.ma60!==undefined) chips += `<span class="mini-stat">MA60 <b>${fmt(reg.ma60,2)}</b></span>`;
    if (reg.ma200!==undefined) chips += `<span class="mini-stat">MA200 <b>${fmt(reg.ma200,2)}</b></span>`;
    if (reg["mom20_pct"]!==undefined) chips += `<span class="mini-stat">20日 <b>${reg["mom20_pct"]>=0?'+':''}${fmt(reg["mom20_pct"],2)}%</b></span>`;
    $('idxRow').innerHTML = chips;
  }
  function renderSliders() {
    let h='';
    DIMS.forEach(k => { h += `<div class="weight-item"><div class="weight-label"><span class="weight-name">${LABELS[k]}<small>${HINTS[k]}</small></span><span class="weight-val"><span id="sv_${k}">${Math.round(Number(state.base[k]))}</span>%</span></div><input type="range" min="0" max="60" step="1" value="${Number(state.base[k])}" id="sw_${k}" aria-label="${LABELS[k]}权重"></div>`; });
    $('sliders').innerHTML = h;
    DIMS.forEach(k => $('sw_'+k).addEventListener('input', e => { state.base[k]=Number(e.target.value); $('sv_'+k).textContent=e.target.value; saveState(); renderWeightsResult(); renderRank(); if(selected) openDetail(selected); }));
    $('strength').value = Math.round(Number(state.strength)*100);
    $('strengthVal').textContent = Math.round(Number(state.strength)*100)+'%';
    $('strength').addEventListener('input', e => { state.strength=Number(e.target.value)/100; $('strengthVal').textContent=e.target.value+'%'; saveState(); renderWeightsResult(); renderRank(); if(selected) openDetail(selected); });
  }
  function renderWeightsResult() {
    const {mult, eff} = effective();
    let h='';
    DIMS.forEach(k => { const delta = eff[k]-Number(state.base[k]||0); const cls=delta>0.05?'delta-up':delta<-0.05?'delta-down':''; h += `<div class="wbar"><div class="wbar-top"><span>${LABELS[k]}</span><b>${eff[k].toFixed(1)}% <span class="${cls}" style="font-weight:500;font-size:10px">（基准${Math.round(Number(state.base[k]))} × ${mult[k].toFixed(3)}）</span></b></div><div class="wbar-track"><div class="wbar-fill" style="width:${clamp(eff[k]/40*100,0,100)}%"></div></div></div>`; });
    $('effectiveBars').innerHTML = h;
    const t=payload.regime.tilt; const s=state.strength;
    $('tiltExplain').innerHTML = `当前市场防御度 <b>${t>=0?'+':''}${t.toFixed(2)}</b>，你的倾斜强度 <b>${Math.round(s*100)}%</b>。${s===0?'已关闭自动倾斜，完全按手动权重。':'高位景气时成长更受重视；市场转冷时，真实现金和低负债更值钱。'}`;
  }
  function stockCard(x,i,nearSet) {
    const r=x.r; const rk=i<3?` top${i+1}`:''; let dots='';
    r.s.forEach((v,j)=>{ dots += `<span class="dot" title="${LABELS[DIMS[j]]}原始分 ${v.toFixed(0)}"><i style="width:${clamp(v,0,100)}%"></i></span>`; });
    return `<article class="stock-card${rk}" data-code="${esc(r.c)}" tabindex="0" role="button" aria-label="${esc(r.n)} 总分${x.total.toFixed(1)}">
      <div class="rank">${i+1}</div>
      <div class="stock-main"><div class="stock-title"><span class="stock-name">${esc(r.n)}</span><span class="code">${esc(r.c)}</span>${r.ratio<=1.10?'<span class="badge-near">≤1.10× 近低位</span>':''}</div>
        <div class="metrics"><span>距底 <b>${fmt(r.ratio,2)}×</b></span><span>PE <b>${fmt(r.pe,1)}</b></span><span>ROE <b>${fmt(r.roe,1)}%</b></span><span>营收 <b>${r.rev>=0?'+':''}${fmt(r.rev,1)}%</b></span></div>
        <div class="dots">${dots}</div></div>
      <div class="score-wrap"><div class="score" style="color:${totalColor(x.total)}">${x.total.toFixed(1)}<small>分</small></div><div class="score-caption">综合评分</div><span class="arrow">⌄</span></div>
    </article>`;
  }
  function renderRank() {
    if(!payload) return;
    const ranked=rankRecords(); const topN=payload.config.top_n||30;
    let list, meta;
    if(query) { const q=query.toLowerCase(); list=ranked.filter(x=>x.r.c.toLowerCase().includes(q)||x.r.n.toLowerCase().includes(q)); meta=`“${esc(query)}” 命中 ${list.length} 只 · 按当前权重排序`; }
    else { list=ranked.slice(0,topN); meta=`全市场合格池 ${ranked.length} 只 · 当前权重下前 ${topN} 名`; }
    $('rankMeta').innerHTML=meta;
    if(!list.length){ $('rankList').innerHTML='<div class="empty"><div class="big">🔎</div>没有找到匹配的股票<br><span style="font-size:11px">试试输入公司简称或六位代码</span></div>'; return; }
    if(query) list=list.slice(0,60);
    $('rankList').innerHTML=list.map((x,i)=>stockCard(x,i)).join('');
  }
  function contributionSummary(r,eff,total) {
    const sorted=[...DIMS].sort((a,b)=>(eff[b]*r.s[DIMS.indexOf(b)])-(eff[a]*r.s[DIMS.indexOf(a)]));
    const best=sorted[0], weak=sorted[sorted.length-1];
    return `当前权重下得分 <b>${total.toFixed(1)}</b>。主要贡献来自 <b>${LABELS[best]}</b>（${(eff[best]*r.s[DIMS.indexOf(best)]/100).toFixed(1)}分）；相对短板是 <b>${LABELS[weak]}</b>（${(eff[weak]*r.s[DIMS.indexOf(weak)]/100).toFixed(1)}分）。`;
  }
  function openDetail(code) {
    const r=payload.records.find(x=>x.c===code); if(!r) return;
    selected=code; const {eff}=effective(); let total=0; for(let i=0;i<6;i++) total+=eff[DIMS[i]]*r.s[i]/100;
    let bars='';
    DIMS.forEach((k,i)=>{const contrib=eff[k]*r.s[i]/100; bars+=`<div class="break-row"><span class="break-label">${LABELS[k]}</span><div class="break-track"><div class="break-fill" style="width:${clamp(r.s[i],0,100)}%"></div></div><span class="break-val">+${contrib.toFixed(1)}</span></div><div class="break-detail">原始分 ${r.s[i].toFixed(1)} / 100　×　生效权重 ${eff[k].toFixed(1)}%</div>`;});
    const metrics=[['收盘价',fmt(r.price,2),'元'],['距底倍数',fmt(r.ratio,3),'×'],['PE(TTM)',fmt(r.pe,2),''],['PB',fmt(r.pb,2),''],['年化ROE',fmt(r.roe,2),'%'],['营收同比',(r.rev>=0?'+':'')+fmt(r.rev,2),'%'],['归母同比',(r.npg>=0?'+':'')+fmt(r.npg,2),'%'],['现金/净利',fmt(r.ocf,2),'×'],['扣非/归母',fmt(r.deduct*100,1),'%'],['资产负债率',fmt(r.debt,2),'%'],['数据来源',r.source&&r.source.indexOf('Baostock')>=0?'Baostock复权':'腾讯复权', ''],['数据日期',payload.as_of,'']];
    $('sheetContent').innerHTML=`<div class="sheet-head"><div><h2>${esc(r.n)}</h2><div class="sheet-sub"><span>${esc(r.c)}</span>${r.ratio<=1.10?'<span class="badge-near">≤1.10× 近历史低位</span>':''}<span>${r.source&&r.source.indexOf('Baostock')>=0?'后复权已核验':'修正后复权'}</span></div></div><button class="sheet-close" id="closeSheet" aria-label="关闭">×</button></div>
      <div class="sheet-score-row"><div class="sheet-total" style="background:${totalColor(total)}"><strong>${total.toFixed(1)}</strong><small>综合评分</small></div><div class="sheet-summary">${contributionSummary(r,eff,total)}</div></div>
      <div class="metric-grid">${metrics.map(m=>`<div class="metric"><div class="k">${m[0]}</div><div class="v">${m[1]} <small>${m[2]}</small></div></div>`).join('')}</div>
      <div class="sub-title">六维得分与加权贡献</div>${bars}
      <div class="sheet-note">距底倍数=乘法后复权收盘÷上市以来后复权最低价，越接近1越近历史底部。原始分是绝对刻度；权重改变时贡献会变，但原始分不变。评分只是研究排序，不是买卖建议。</div>`;
    $('closeSheet').onclick=closeDetail; $('mask').classList.add('show'); $('sheet').classList.add('show'); document.body.style.overflow='hidden';
    document.querySelectorAll('.stock-card').forEach(el=>el.classList.toggle('open',el.dataset.code===code));
  }
  function closeDetail() { selected=null; $('mask').classList.remove('show'); $('sheet').classList.remove('show'); document.body.style.overflow=''; document.querySelectorAll('.stock-card.open').forEach(el=>el.classList.remove('open')); }

  // ===== 并购雷达 =====
  const MA_CAT_ORDER = ['major','control','acquisition','divestiture','equity_transfer'];
  function maTime(iso) {
    if(!iso) return '—';
    const d=new Date(iso); if(Number.isNaN(d.getTime())) return String(iso).slice(5,16).replace('T',' ');
    const mm=String(d.getMonth()+1).padStart(2,'0'),dd=String(d.getDate()).padStart(2,'0'),hh=String(d.getHours()).padStart(2,'0'),mi=String(d.getMinutes()).padStart(2,'0');
    return `${mm}-${dd} ${hh}:${mi}`;
  }
  function maRelative(iso) {
    const d=new Date(iso); if(Number.isNaN(d.getTime())) return '';
    const mins=Math.round((Date.now()-d.getTime())/60000);
    if(mins<1) return '刚刚'; if(mins<60) return mins+'分钟前'; if(mins<1440) return Math.floor(mins/60)+'小时前'; if(mins<2880) return '昨天';
    return `${d.getMonth()+1}月${d.getDate()}日`;
  }
  function renderMa() {
    if(!maPayload || !Array.isArray(maPayload.events)) { $('maList').innerHTML='<div class="empty"><div class="big">📡</div>并购雷达数据尚未发布<br><span style="font-size:11px">稍后点刷新</span></div>'; return; }
    $('maHighNew').textContent=maPayload.high_new ?? '—';
    $('maTotal').textContent=maPayload.total ?? maPayload.events.length;
    $('maUpdated').textContent=maTime(maPayload.updated_at);
    $('maTopicLabel').textContent=MA_TOPIC; $('maTopicLabel').style.cursor='pointer'; $('maTopicLabel').title='点击打开 ntfy 订阅页'; $('maTopicLabel').onclick=()=>window.open('https://ntfy.sh/'+MA_TOPIC,'_blank');
    const events=maPayload.events;
    let filters=[['all','全部',events.length],['high','高信号',events.filter(e=>e.priority==='high').length]];
    MA_CAT_ORDER.forEach(k=>filters.push([k,maPayload.categories[k].label,events.filter(e=>e.category===k).length]));
    $('maFilters').innerHTML=filters.map(f=>`<button class="ma-filter ${maFilter===f[0]?'active':''}" data-ma="${f[0]}">${f[1]}<small>${f[2]}</small></button>`).join('');
    let list=events.filter(e=>maFilter==='all'?true:(maFilter==='high'?e.priority==='high':e.category===maFilter));
    list=list.slice().sort((a,b)=>String(b.last_time).localeCompare(String(a.last_time)));
    if(!list.length){ $('maList').innerHTML='<div class="empty"><div class="big">🕊️</div>这个分类暂时没有事件</div>'; return; }
    let html='',lastDay='';
    list.forEach(e=>{
      const d=new Date(e.last_time||e.first_time); const day=Number.isNaN(d.getTime())?'近期':`${d.getMonth()+1}月${d.getDate()}日`;
      if(day!==lastDay){ html+=`<div class="ma-day">${day}</div>`; lastDay=day; }
      const fresh=e.stage==='new' && e.priority!=='low';
      const cat=maPayload.categories[e.category]||{label:e.category,icon:''};
      html+=`<article class="ma-card ${e.priority}${e.category}" data-url="${esc(e.url)}">
        <div class="ma-card-top"><span class="ma-badge ${e.category}">${cat.label}</span><span class="ma-time">${maRelative(e.last_time||e.first_time)} · ${maTime(e.last_time||e.first_time)}</span></div>
        <div class="ma-stockline"><span class="ma-stockname">${esc(e.name)}</span><span class="ma-code">${esc(e.code)}</span><span class="ma-stage ${e.stage}">${e.stage_label||e.stage}</span></div>
        <h3>${esc(e.title)}</h3>
        <div class="ma-card-bottom"><span class="ma-meta">${e.priority==='high'?'高信号 · ':''}${fresh?'首次披露，可推送提醒':'状态更新 · 仅站内展示'}${e.docs>1?' · 同组公告'+e.docs+'份':''}</span><a class="ma-link" href="${esc(e.url)}" target="_blank" rel="noopener">查看原文 ↗</a></div>
      </article>`;
    });
    $('maList').innerHTML=html;
  }
  async function refreshMa(silent=false) {
    const btn=$('maRefresh'); if(btn && btn.classList.contains('loading')) return;
    if(btn) btn.classList.add('loading');
    try {
      const res=await fetch('ma.json?ts='+Date.now(),{cache:'no-store'}); if(!res.ok) throw new Error('HTTP '+res.status);
      const data=await res.json(); if(!Array.isArray(data.events)) throw new Error('bad ma data');
      maPayload=data; try{localStorage.setItem('lowPriceMobile.lastMa',JSON.stringify(data));}catch(e){}
      renderMa(); if(!silent) toast('并购雷达已刷新');
    } catch(e) { if(!silent) toast('暂时无法联网，显示上次雷达数据'); }
    finally { if(btn) btn.classList.remove('loading'); }
  }
  if($('maRefresh')) $('maRefresh').addEventListener('click',()=>refreshMa(false));
  if($('maFilters')) $('maFilters').addEventListener('click',e=>{const b=e.target.closest('[data-ma]');if(!b)return;maFilter=b.dataset.ma;renderMa();});
  setInterval(()=>{ if($('view-ma') && $('view-ma').classList.contains('active')) refreshMa(true); },60000);

  function renderAll() { renderHeader(); renderMarket(); renderSliders(); renderWeightsResult(); renderRank(); renderMa(); }

  // navigation
  document.querySelectorAll('.nav-btn').forEach(btn=>btn.addEventListener('click',()=>{document.querySelectorAll('.nav-btn').forEach(b=>b.classList.remove('active'));btn.classList.add('active');document.querySelectorAll('.view').forEach(v=>v.classList.remove('active'));$('view-'+btn.dataset.view).classList.add('active');window.scrollTo({top:0,behavior:'smooth'});}));
  $('rankList').addEventListener('click',e=>{const c=e.target.closest('.stock-card');if(c)openDetail(c.dataset.code);});
  $('rankList').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('stock-card')){e.preventDefault();openDetail(e.target.dataset.code);}});
  $('mask').addEventListener('click',closeDetail);
  $('search').addEventListener('input',e=>{query=e.target.value.trim();$('clearSearch').classList.toggle('show',!!query);renderRank();});
  $('clearSearch').onclick=()=>{query='';$('search').value='';$('clearSearch').classList.remove('show');renderRank();$('search').focus();};
  $('resetWeights').onclick=()=>{state={base:Object.assign({},defaults),strength:payload.config.auto_strength};try{localStorage.removeItem(STORE);}catch(e){}renderSliders();renderWeightsResult();renderRank();toast('已恢复默认权重');};
  $('copyWeights').onclick=async()=>{const txt=JSON.stringify({base_weights:state.base,auto_strength:state.strength},null,2);try{await navigator.clipboard.writeText(txt);toast('权重配置已复制');}catch(e){const ta=document.createElement('textarea');ta.value=txt;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');toast('权重配置已复制');}catch(_){prompt('复制权重配置',txt);}ta.remove();}};
  $('refreshBtn').addEventListener('click',async()=>{const btn=$('refreshBtn');if(btn.classList.contains('loading'))return;btn.classList.add('loading');try{const res=await fetch('data.json?ts='+Date.now(),{cache:'no-store'});if(!res.ok)throw new Error('HTTP '+res.status);const data=await res.json();if(!data.records||!data.regime)throw new Error('bad data');payload=data;try{localStorage.setItem('lowPriceMobile.lastData',JSON.stringify(data));}catch(e){}renderAll();if(selected)openDetail(selected);toast('已更新至 '+payload.as_of);}catch(e){toast('暂时无法联网，显示上次缓存');}finally{btn.classList.remove('loading');}});

  if(payload) renderAll(); else $('rankList').innerHTML='<div class="empty"><div class="big">⚠️</div>没有读到评分数据<br><span style="font-size:11px">请确认 data.json 已生成，然后重试</span></div>';
  refreshMa(true);
  if('serviceWorker' in navigator && (location.protocol==='https:'||location.hostname==='localhost'||location.hostname==='127.0.0.1')) {
    window.addEventListener('load',()=>navigator.serviceWorker.register('sw.js').catch(()=>{}));
  }
})();
