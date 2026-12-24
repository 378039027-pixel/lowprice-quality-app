#!/usr/bin/env python3
"""把最新评分数据渲染为可交互 HTML 和 Obsidian Markdown 快照。纯标准库。"""
import json, os, sys, html
from datetime import datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
VAULT = ROOT.parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import score_engine as se

OUTDIR = VAULT / '08 动态评分'
HTML_OUT = OUTDIR / '低位优质股动态评分表.html'
MD_OUT = OUTDIR / '每日评分快照.md'

CSS = r"""
:root{--ink:#182823;--muted:#66736e;--line:#dce3dd;--paper:#f5f3ed;--card:#fffdf8;--brand:#1f5f4a;--brand2:#2e7d63;--gold:#b77b25;--red:#b64935;--soft:#eaf1ec}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;line-height:1.55}
.wrap{max-width:1500px;margin:0 auto;padding:30px 22px 56px}
header{display:flex;justify-content:space-between;gap:24px;align-items:flex-end;margin-bottom:22px;flex-wrap:wrap}
h1{font-family:"Songti SC","STSong",Georgia,serif;font-size:34px;letter-spacing:.02em;margin:0 0 8px;color:#173e32}.eyebrow{font-size:12px;letter-spacing:.18em;color:var(--gold);font-weight:700;text-transform:uppercase;margin-bottom:8px}.sub{color:var(--muted);font-size:14px;max-width:760px}.stamp{background:#193f35;color:#f4ead1;padding:10px 15px;border-radius:10px;font-size:13px;white-space:nowrap}.stamp b{color:#fff;font-weight:650}
.cards{display:grid;grid-template-columns:1.25fr 1fr;gap:16px;margin-bottom:16px}.card{background:var(--card);border:1px solid #e3ded2;border-radius:16px;padding:19px 21px;box-shadow:0 5px 18px rgba(36,48,39,.045)}
h2{font-size:15px;margin:0 0 12px;color:#25483e;display:flex;justify-content:space-between;align-items:center}.hint{font-size:12px;color:var(--muted);font-weight:400}
.regime-top{display:flex;align-items:baseline;gap:12px}.risk-num{font-size:38px;line-height:1;font-weight:750;color:var(--brand);font-variant-numeric:tabular-nums}.risk-label{font-size:14px;font-weight:700;padding:3px 10px;border-radius:99px;background:#e3f0ea;color:#17513e}.gauge{position:relative;height:11px;border-radius:20px;margin:17px 0 8px;background:linear-gradient(90deg,#4c8ba1 0%,#75a8ae 27%,#c5c7aa 48%,#e2b56e 68%,#d9764f 100%)}.marker{position:absolute;top:-5px;width:5px;height:21px;border-radius:4px;background:#172b24;box-shadow:0 0 0 2px #fff;transform:translateX(-50%)}.scale{display:flex;justify-content:space-between;font-size:11px;color:var(--muted)}.regime-note{font-size:13px;color:#3e534d;margin-top:11px}.regime-note b{color:var(--brand)}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.stat{background:#f5f6ef;border-radius:11px;padding:10px 12px}.stat .k{font-size:11px;color:var(--muted)}.stat .v{font-size:20px;font-weight:700;margin-top:1px;font-variant-numeric:tabular-nums}
.controls{display:grid;grid-template-columns:1.8fr 1fr;gap:22px}.sliders{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px 24px}.slider-row{display:grid;grid-template-columns:78px 1fr 38px;align-items:center;gap:9px;font-size:13px}.slider-row label{font-weight:600}.slider-row output{text-align:right;font-variant-numeric:tabular-nums;color:var(--brand);font-weight:700}.slider-row small{display:block;font-size:11px;color:var(--muted);font-weight:400;line-height:1.25}
input[type=range]{width:100%;accent-color:var(--brand);cursor:pointer;height:4px}
.auto-box{background:#f5f6ef;border-radius:12px;padding:13px 15px}.auto-title{display:flex;justify-content:space-between;font-size:13px;font-weight:650;margin-bottom:8px}.auto-title output{color:var(--gold)}.auto-note{font-size:11px;color:var(--muted);line-height:1.5;margin:6px 0 0}.actions{margin-top:10px;display:flex;gap:8px;flex-wrap:wrap}button{border:1px solid #cbd8d0;background:#fff;border-radius:8px;padding:6px 11px;font-size:12px;cursor:pointer;color:#23483d;font-family:inherit}button:hover{background:#edf5f0}button.primary{background:var(--brand);border-color:var(--brand);color:white}
.effective{margin-top:15px;border-top:1px dashed #d8dccf;padding-top:13px}.weights-list{display:grid;grid-template-columns:repeat(6,1fr);gap:8px}.w-item{font-size:12px}.w-line{display:flex;justify-content:space-between;margin-bottom:4px}.w-line b{font-variant-numeric:tabular-nums}.w-track{height:5px;border-radius:5px;background:#e8ece4;overflow:hidden}.w-fill{height:100%;border-radius:5px;background:linear-gradient(90deg,#1f5f4a,#69a891)}.w-delta{color:var(--muted);font-size:10px;margin-top:2px}.w-delta.up{color:#1f7658}.w-delta.down{color:#a35c32}
.table-card{padding-bottom:8px}.table-meta{font-size:12px;color:var(--muted);margin-bottom:10px}.legend{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.chip{display:inline-block;padding:1px 7px;border-radius:99px;font-size:11px;background:#e2f0e8;color:#15513c;font-weight:650}.chip.warm{background:#f7ead6;color:#805416}
.table-scroll{overflow-x:auto;border:1px solid #e6e3d9;border-radius:11px}table{border-collapse:collapse;width:100%;min-width:1210px;font-size:12.5px}th{background:#edf2ea;color:#41564f;font-weight:650;text-align:right;padding:10px 9px;white-space:nowrap;position:sticky;top:0}th:nth-child(1),th:nth-child(2),td:nth-child(1),td:nth-child(2){text-align:left}th:nth-child(3),td:nth-child(3){text-align:center}td{padding:9px 9px;border-top:1px solid #edf0e8;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}tbody tr:hover{background:#f7faef}.rank{display:inline-flex;width:25px;height:25px;align-items:center;justify-content:center;border-radius:50%;background:#e8eee7;color:#4f625a;font-weight:700;font-size:12px}.rank.r1{background:#e5c36f;color:#473212}.rank.r2{background:#cfd8d4;color:#33443d}.rank.r3{background:#e4b693;color:#57321b}.name{font-weight:700;color:#1e4037}.code{font-size:10.5px;color:#75817c;margin-left:5px;font-variant-numeric:tabular-nums}.total{font-weight:800;font-size:15px;border-radius:7px;padding:4px 8px;display:inline-block;min-width:48px;text-align:center;color:#fff}.num{font-weight:600}.muted{color:#8b948f}.heat{border-radius:6px;padding:3px 6px;display:inline-block;min-width:37px;text-align:center;font-weight:650}.pos{color:#15513c;font-weight:700}.small-note{font-size:11.5px;color:var(--muted);padding:10px 3px 4px}.foot{margin-top:18px;font-size:12px;color:#6d7973;display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}
@media(max-width:1000px){.cards,.controls{grid-template-columns:1fr}.weights-list{grid-template-columns:repeat(3,1fr)}}@media(max-width:620px){.wrap{padding:20px 12px 40px}h1{font-size:27px}.sliders{grid-template-columns:1fr}.stats{grid-template-columns:repeat(3,1fr)}}
"""

JS = r"""
const DIMS=["position","valuation","roe","cash","growth","safety"];
const LABELS={position:"低位程度",valuation:"估值吸引力",roe:"盈利能力",cash:"利润含金量",growth:"成长性",safety:"财务安全"};
const SHORT={position:"低位",valuation:"估值",roe:"ROE",cash:"含金量",growth:"成长",safety:"安全"};
const TIPS={position:"越接近上市以来复权最低价越高；比值=复权收盘/复权历史最低",valuation:"PE(TTM)与PB的绝对吸引力，各自0-100后各占一半；负值/亏损计0",roe:"年化ROE，5%→0分、25%→100分",cash:"扣非/归母与经营现金流/归母各半；前者0.5→0分、1.0→100分；后者0.3→0分、1.0→100分",growth:"营收同比×60%+归母同比×40%；营收-10%→0、30%→100；净利-20%→0、80%→100",safety:"资产负债率80%→0分、20%→100分"};
const KEY="lowPriceQualityScore.v1";
const defaultState={base:Object.assign({},payload.config.base_weights),strength:payload.config.auto_strength};
let state=defaultState;
try{const saved=JSON.parse(localStorage.getItem(KEY)||"null");if(saved&&saved.base&&DIMS.every(k=>Number.isFinite(saved.base[k]))){state={base:saved.base,strength:Number.isFinite(saved.strength)?saved.strength:defaultState.strength};}}catch(e){}
const $=id=>document.getElementById(id);
const fmt=(x,d=1)=>x===null||x===undefined||Number.isNaN(Number(x))?"—":Number(x).toFixed(d);
function clamp(x,a,b){return Math.max(a,Math.min(b,x));}
function effective(){
 const t=payload.regime.tilt,s=clamp(Number(state.strength),0,1);
 const baseMult={position:1+0.20*t,valuation:1+0.10*t,roe:1,cash:1+0.30*t,growth:1-0.30*t,safety:1+0.30*t};
 const mult={};DIMS.forEach(k=>mult[k]=1+s*(baseMult[k]-1));
 const raw={};let sum=0;DIMS.forEach(k=>{raw[k]=Math.max(0,Number(state.base[k])||0)*mult[k];sum+=raw[k];});
 if(sum<=0){DIMS.forEach(k=>{raw[k]=defaultState.base[k];sum+=raw[k];mult[k]=1;});}
 const eff={};DIMS.forEach(k=>eff[k]=raw[k]/sum*100);
 return {mult,eff};
}
function heat(score){const a=(0.07+0.58*score/100).toFixed(3);return `background:rgba(31,115,88,${a});color:${score>=62?'#fff':'#173d31'}`;}
function totalColor(score){const x=clamp((score-45)/40,0,1);const r=Math.round(56+(31-56)*x),g=Math.round(108+(95-108)*x),b=Math.round(91+(74-91)*x);return `rgb(${r},${g},${b})`;}
function syncControls(){
 DIMS.forEach(k=>{$("w_"+k).value=state.base[k];$("v_"+k).textContent=String(Math.round(Number(state.base[k])));});
 $("strength").value=Math.round(Number(state.strength)*100);$("v_strength").textContent=Math.round(Number(state.strength)*100)+"%";
}
function render(){
 const {mult,eff}=effective();
 let htmlW="";
 DIMS.forEach(k=>{const delta=eff[k]-Number(defaultState.base[k]);const cls=delta>0.05?"up":delta<-0.05?"down":"";htmlW+=`<div class="w-item" title="${TIPS[k]}"><div class="w-line"><span>${LABELS[k]}</span><b>${eff[k].toFixed(1)}%</b></div><div class="w-track"><div class="w-fill" style="width:${clamp(eff[k]/35*100,0,100)}%"></div></div><div class="w-delta ${cls}">基准 ${Number(state.base[k]).toFixed(0)} → ${eff[k].toFixed(1)}%</div></div>`;});
 $("weights").innerHTML=htmlW;
 const ranked=payload.records.map(r=>{let total=0;for(let i=0;i<6;i++)total+=eff[DIMS[i]]*r.s[i]/100;return {r,total};}).sort((a,b)=>b.total-a.total||a.r.c.localeCompare(b.r.c));
 const top=ranked.slice(0,payload.config.top_n);
 let rows="";
 top.forEach((x,i)=>{const r=x.r;const rk=i<3?" r"+(i+1):"";const near=r.ratio<=1.10;let cells="";
  r.s.forEach((v,j)=>{cells+=`<td><span class="heat" style="${heat(v)}" title="${LABELS[DIMS[j]]}原始分 ${v.toFixed(1)}">${v.toFixed(0)}</span></td>`;});
  rows+=`<tr><td><span class="rank${rk}">${i+1}</span></td><td><span class="name">${r.n}</span><span class="code">${r.c}</span>${near?' <span class="chip">≤1.10×</span>':''}</td><td><span class="total" style="background:${totalColor(x.total)}">${x.total.toFixed(1)}</span></td><td class="num">${fmt(r.price,2)}</td><td><span class="${r.ratio<=1.10?'pos':''}">${fmt(r.ratio,2)}</span></td><td>${fmt(r.pe,1)}</td><td>${fmt(r.pb,2)}</td><td>${fmt(r.roe,1)}%</td><td>${fmt(r.ocf,2)}</td><td>${fmt(r.rev,1)}%</td><td>${fmt(r.npg,1)}%</td><td>${fmt(r.debt,1)}%</td>${cells}</tr>`;});
 $("tbody").innerHTML=rows;$("shown").textContent=payload.records.length.toLocaleString();$("rankedN").textContent=ranked.length.toLocaleString();
}
DIMS.forEach(k=>{const el=$("w_"+k);el.addEventListener("input",()=>{state.base[k]=Number(el.value);$("v_"+k).textContent=el.value;try{localStorage.setItem(KEY,JSON.stringify(state));}catch(e){}render();});});
$("strength").addEventListener("input",()=>{state.strength=Number($("strength").value)/100;$("v_strength").textContent=$("strength").value+"%";try{localStorage.setItem(KEY,JSON.stringify(state));}catch(e){}render();});
$("reset").onclick=()=>{state={base:Object.assign({},defaultState.base),strength:defaultState.strength};try{localStorage.removeItem(KEY);}catch(e){}syncControls();render();};
$("copy").onclick=async()=>{const txt=JSON.stringify({base_weights:state.base,auto_strength:state.strength},null,2);try{await navigator.clipboard.writeText(txt);$("copy").textContent="已复制";setTimeout(()=>$("copy").textContent="复制当前权重 JSON",1500);}catch(e){window.prompt("复制以下权重配置：",txt);}};
syncControls();render();
"""


def render(payload):
    OUTDIR.mkdir(parents=True, exist_ok=True)
    js_payload = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    reg = payload["regime"]
    risk = reg["risk_score"]
    tilt = reg["tilt"]
    direction = "偏弱，自动提高低位、现金质量、财务安全与估值权重，降低成长权重" if tilt > 0.02 else ("偏强，自动提高成长权重，降低防御维度权重" if tilt < -0.02 else "中性，自动倾斜基本不改变基准权重")
    stamp = html.escape(payload["generated_at"])
    asof = html.escape(payload["as_of"])
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>低位优质股 · 动态权重评分表 · {asof}</title><style>{CSS}</style></head><body><div class="wrap">
<header><div><div class="eyebrow">Low-Price · Quality · Dynamic Scorecard</div><h1>低位优质股 · 动态权重评分表</h1><div class="sub">全市场重筛后的六维评分。基准权重由你决定；市场状态只做有上限的自动倾斜。分数是研究排序工具，不是收益预测或买卖信号。</div></div><div class="stamp">数据截至 <b>{asof}</b><br>生成于 {stamp}</div></header>
<div class="cards"><section class="card"><h2>市场状态 <span class="hint">沪深300趋势与动量的确定性规则</span></h2><div class="regime-top"><div class="risk-num">{risk:.0f}</div><div><span class="risk-label">{html.escape(reg['label'])}</span><div class="hint">风险偏好分 0–100</div></div></div><div class="gauge"><div class="marker" style="left:{risk:.1f}%"></div></div><div class="scale"><span>0 极冷</span><span>50 中性</span><span>100 极热</span></div><div class="regime-note">当前状态：<b>{direction}</b>。自动倾斜强度乘数 <b>{tilt:+.2f}</b>（正=防御，负=进攻）。</div></section>
<section class="card"><h2>本次重筛快照</h2><div class="stats"><div class="stat"><div class="k">参与横截面评分</div><div class="v" id="rankedN">—</div></div><div class="stat"><div class="k">展示排名</div><div class="v">Top {payload['config']['top_n']}</div></div><div class="stat"><div class="k">策略版本</div><div class="v" style="font-size:15px;padding-top:4px">六维透明规则 v1</div></div></div><div class="hint" style="margin-top:11px">初筛池：当日有成交、归母与扣非均为正、PE/PB为正、年化ROE≥8%、经营现金流为正、资产负债率≤75%的沪深主板及创业板A股；排序时再只保留已核验上市满3年的公司。PE为TTM，财务指标取最新披露报告期。</div></section></div>
<section class="card controls"><div><h2>手动权重 <span class="hint">拖动后即时重排；权重无需手动凑成100，系统会归一化</span></h2><div class="sliders">
{''.join(f'<div class="slider-row"><label for="w_{k}">{se.LABELS[k]}<small>{TIPS_HTML[k]}</small></label><input id="w_{k}" type="range" min="0" max="50" step="1" value="{payload["config"]["base_weights"][k]}"><output id="v_{k}">{payload["config"]["base_weights"][k]:g}</output></div>' for k in se.DIMS)}
</div></div><div class="auto-box"><div class="auto-title"><span>自动倾斜强度</span><output id="v_strength">—</output></div><input id="strength" type="range" min="0" max="100" step="5" style="width:100%"><p class="auto-note">100%＝启用完整规则，各维度受自动倾斜影响的相对幅度上限为 ±30%；0%＝完全使用手动权重。基准权重保存在本浏览器；每日数据更新不会覆盖你的本地设置。</p><div class="actions"><button class="primary" id="reset">恢复默认权重</button><button id="copy">复制当前权重 JSON</button></div></div>
<div class="effective" style="grid-column:1/-1"><h2>今日生效权重 <span class="hint">已包含市场倾斜并归一化到100%</span></h2><div class="weights-list" id="weights"></div></div></section>
<section class="card table-card" style="margin-top:16px"><h2>综合评分排名 <span class="legend"><span class="chip">≤1.10×</span> 复权收盘/历史最低≤1.10</span></h2><div class="table-meta">总分 = Σ（生效权重 × 维度原始分）÷100。维度分为0–100的绝对刻度，不由当日排名强行拉开；颜色越深分越高。悬停表头或分数可看口径。</div>
<div class="table-scroll"><table><thead><tr><th>排名</th><th>公司</th><th>总分</th><th>收盘价</th><th title="{TIPS['position']}">复权距底倍数</th><th title="滚动市盈率TTM，>40倍或亏损计0分">PE(TTM)</th><th>PB</th><th title="年化ROE，5%→0分、25%→100分">ROE年化</th><th title="{TIPS['cash']}">现金/净利</th><th title="{TIPS['growth']}">营收同比</th><th>归母同比</th><th>负债率</th>{''.join(f'<th title="{TIPS[k]}">{se.LABELS[k]}</th>' for k in se.DIMS)}</tr></thead><tbody id="tbody"></tbody></table></div>
<div class="small-note">“复权距底倍数”越小越接近上市以来历史低位；例如1.00=恰在历史最低，2.00=仍为历史最低的两倍。历史低位采用乘法后复权口径；盘中价格与财务字段更新会有延迟。排名只表示在当前规则下的相对优先级。</div></section>
<footer class="foot"><div>模型定位：低价 ≠ 低估，优质 ≠ 会涨。评分用于缩小研究范围；正式决策前仍需核对财报原文、行业竞争、治理与估值假设。</div><div>自动更新：工作日收盘后 · 本地文件 · 无需联网打开本页</div></footer>
</div><script>const payload={js_payload};{JS}</script></body></html>"""
    HTML_OUT.write_text(page, encoding="utf-8")
    # Markdown snapshot with default weights, effective weights and top30
    base = payload["config"]["base_weights"]
    tilt = payload["regime"]["tilt"]
    rawm = {"position": 1 + .20 * tilt, "valuation": 1 + .10 * tilt, "roe": 1.0, "cash": 1 + .30 * tilt, "growth": 1 - .30 * tilt, "safety": 1 + .30 * tilt}
    raw = {k: base[k] * (1 + payload["config"]["auto_strength"] * (rawm[k] - 1)) for k in se.DIMS}
    tot = sum(raw.values()); eff = {k: raw[k] / tot * 100 for k in se.DIMS}
    recs = sorted(payload["records"], key=lambda r: -sum(eff[k] * r["s"][i] / 100 for i, k in enumerate(se.DIMS)))
    lines = ["# 每日评分快照", "", f"> 数据截至 **{payload['as_of']}**；生成于 {payload['generated_at']}。交互调权请打开 [[08 动态评分/低位优质股动态评分表.html|动态评分表]]。", "",
             "## 今日市场状态与默认权重", "", f"- 沪深300风险偏好分：**{payload['regime']['risk_score']:.1f}/100**（{payload['regime']['label']}）；自动倾斜乘数 {tilt:+.2f}。",
             f"- 参与评分：**{len(payload['records'])}只**（已核验真实复权低位的合格池）；展示前{payload['config']['top_n']}。", "", "| 维度 | 手动基准权重 | 自动乘数 | 生效权重 |", "|---|---:|---:|---:|"]
    for k in se.DIMS:
        lines.append(f"| {se.LABELS[k]} | {base[k]:g} | {payload['regime']['tilt']:+.2f}→{eff[k]/base[k]:.3f} | {eff[k]:.1f}% |")
    lines += ["", "> 自动乘数已按选择的倾斜强度折算；表中生效权重为归一化后的百分比。", "", "## 默认权重下的 Top " + str(payload["config"]["top_n"]), "",
              "| 排名 | 代码 | 公司 | 总分 | 收盘 | 距底倍数 | PE(TTM) | PB | ROE年化 | 营收同比 | 归母同比 | 现金/净利 | 负债率 |", "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for i, r in enumerate(recs[:payload["config"]["top_n"]], 1):
        score = sum(eff[k] * r["s"][j] / 100 for j, k in enumerate(se.DIMS))
        lines.append(f"| {i} | {r['c']} | {r['n']} | **{score:.1f}** | {r['price']:.2f} | {r['ratio']:.2f}{' ⭐' if r['ratio']<=1.10 else ''} | {r['pe']:.1f} | {r['pb']:.2f} | {r['roe']:.1f}% | {r['rev']:.1f}% | {r['npg']:.1f}% | {r['ocf']:.2f} | {r['debt']:.1f}% |")
    lines += ["", "## 评分口径速查", "", "- **低位程度**：`100×exp(-ln2×max(R-1,0)/1.5)`，R=后复权收盘/上市以来后复权最低价；越接近1越高。", "- **估值吸引力**：PE(TTM)与PB各占一半，低估值高分；负值计0。", "- **盈利能力**：年化ROE，5%→0分，25%→100分。", "- **利润含金量**：扣非/归母、经营现金流/归母各半；后者为负或利润为负则该维0分。", "- **成长性**：营收同比权重60%、归母同比40%；极端高增长封顶100。", "- **财务安全**：资产负债率80%→0分，20%→100分。", "- **动态倾斜**：风险偏好低于50时，低位×（1+0.20×强度×防御度）、估值×（1+0.10×…）、现金质量×（1+0.30×…）、安全×（1+0.30×…）、成长×（1−0.30×…）。偏强时反向。ROE不倾斜。", "", "> 模型为研究排序工具，不构成投资建议。详细说明见 [[08 动态评分/评分规则与每日更新说明|评分规则与每日更新说明]]。"]
    MD_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")


TIPS = {
    "position": "越接近历史低位越高", "valuation": "PE与PB各半，越低越高", "roe": "年化ROE，5%→0分，25%→100分",
    "cash": "扣非占比+现金含量各半", "growth": "营收60%+净利40%，封顶100", "safety": "负债率80%→0分，20%→100分",
}
TIPS_HTML = {"position": "距历史低位", "valuation": "PE/PB 双低", "roe": "资本回报", "cash": "扣非+现金流", "growth": "营收+净利", "safety": "低负债"}

if __name__ == "__main__":
    payload_path = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "cache" / "dashboard_payload.json")
    render(json.loads(Path(payload_path).read_text(encoding="utf-8")))
    print("rendered", HTML_OUT, MD_OUT)
