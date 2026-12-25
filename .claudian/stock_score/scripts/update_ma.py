#!/usr/bin/env python3
"""A股并购雷达：扫描东方财富全市场公告流，提取重大重组/控制权/收购/出售事件，写入手机 PWA 并可推送。
纯标准库。--seed 只建历史基线不发通知；正常增量运行只对首次出现的实质公告发通知。
"""
import os, sys, json, re, time, argparse, urllib.request, urllib.error, urllib.parse
from pathlib import Path
from datetime import datetime, timezone, timedelta
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parents[1]
CACHE = ROOT / 'cache'; MOBILE = BASE / 'mobile'
STATE = CACHE / 'ma_state.json'
CST = timezone(timedelta(hours=8))
API = 'https://np-anotice-stock.eastmoney.com/api/security/ann'
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131 Safari/537.36', 'Referer': 'https://data.eastmoney.com/notices/'}
CATS = {
    'major': {'label': '重大资产重组', 'priority': 'high', 'icon': '重组'},
    'control': {'label': '控制权 / 要约收购', 'priority': 'high', 'icon': '控制权'},
    'acquisition': {'label': '收购资产 / 股权', 'priority': 'medium', 'icon': '收购'},
    'divestiture': {'label': '出售 / 剥离资产', 'priority': 'medium', 'icon': '出售'},
    'equity_transfer': {'label': '股东股份转让', 'priority': 'low', 'icon': '股份转让'},
}
ADVISOR_WORDS = ['主承销商','承销商','合规性报告','合规性的报告','中证鹏元','信用评级','资信评级','评级机构','法律意见书', '法律意见', '核查意见', '专项说明', '独立意见', '独立董事', '监事会', '保荐', '财务顾问', '评估报告', '资产评估', '审计报告', '审阅报告', '备考合并', '备考财务报表', '会计师事务所', '律师事务所', '董事会关于', '一般风险提示', '风险提示公告', '募集说明书', '发行保荐书', '上市保荐书', '持续督导', '核查报告', '验证报告']
EXCLUDE_WORDS = ['回购', '增持', '减持', '质押', '解除质押', '担保', '募集资金', '现金管理', '委托理财', '诉讼', '仲裁', '限制性股票', '股票期权', '股权激励', '员工持股', '可转债转股', '转股价格', '配股', '业绩承诺', '业绩补偿', '终止上市风险', '可能终止上市', '退市风险', '风险警示', '停牌核查', '股票交易异常波动', '股东大会', '股东会', '议事规则', '公司章程', '独立董事', '高管', '辞职', '聘任', '续聘', '审计机构', '会计政策', '业绩预告', '业绩快报', '投资者关系', '中标', '重大合同', '日常关联交易', '减持计划', '股份变动', '限售股份', '解除限售', '司法拍卖', '被动稀释', '权益分派', '分红', '派息', '更名', '注册地址', '注册资本', '章程', '议事规则', '问询函的回复', '延期回复', 'H股', '全球发售', '招股', '上市申请']
MAJOR_RE = re.compile(r'重大资产重组|重大资产购买|重大资产出售|发行股份.{0,24}购买资产|购买资产并募集配套资金|吸收合并|换股合并|重组上市|借壳上市')
CONTROL_RE = re.compile(r'要约收购|收购报告书|控制权|实际控制人.{0,8}(?:发生)?(?:变更|变动)|控股股东(?:拟)?变更|无实际控制人|表决权委托|表决权放弃')
ACQ_RE = re.compile(r'(收购|购买|受让|取得).{0,32}(股权|资产|权益|合伙份额|财产份额|业务|控制权|公司)')
DIV_RE = re.compile(r'(出售|转让|剥离|处置|挂牌转让).{0,34}(股权|资产|权益|份额|业务|产权)')
EQ_RE = re.compile(r'(协议转让|公开征集转让|股份转让).{0,22}(公司)?(部分)?股份|协议转让公司.{0,8}股份')
TERMINATE = ['终止', '失败', '撤回', '否决', '取消', '暂停', '暂不']
PROGRESS = ['进展', '延长', '有效期', '授权期限', '发行情况报告书', '完成', '过户', '获批', '批准', '核准', '注册生效', '同意注册', '受理', '审核', '问询', '反馈', '中止', '恢复', '上会', '交割', '备案', '工商变更', '变更登记', '取得确认', '合规性确认', '无条件通过', '有条件通过', '获得受理', '注册批文', '持续督导', '实施情况报告书', '实施进展', '发行情况报告书', '上市流通', '注册稿', '调整', '业绩承诺', '补偿安排', '注册结果', '发行结果']
REVISE = ['修订', '补充', '更正', '二次', '回复', '说明']


def now_cst(): return datetime.now(CST)
def parse_dt(s):
    # API: YYYY-MM-DD HH:MM:SS:fff
    parts = s.split(':')
    if len(parts) == 4:
        base = ':'.join(parts[:3]); ms = parts[3]
        return datetime.strptime(base, '%Y-%m-%d %H:%M:%S').replace(microsecond=int(ms) * 1000, tzinfo=CST)
    return datetime.strptime(s[:19], '%Y-%m-%d %H:%M:%S').replace(tzinfo=CST)


def api_page(page, size=100):
    q = urllib.parse.urlencode({'sr': -1, 'page_size': size, 'page_index': page, 'ann_type': 'A', 'client_source': 'web', 'f_node': 0, 's_node': 0})
    last = None
    for att in range(4):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(API + '?' + q, headers=UA), timeout=20).read()
            j = json.loads(raw.decode('utf-8', 'replace'))
            return (j.get('data') or {}).get('list') or []
        except Exception as e:
            last = e; time.sleep(0.7 * (att + 1))
    raise last


def pick_stock(item):
    codes = item.get('codes') or []
    # 优先真正的股票代码，排除可转债、基金等
    for c in codes:
        code = str(c.get('stock_code') or '')
        ann = str(c.get('ann_type') or '')
        if re.match(r'^(60|68|00|30|83|87|92|43)', code) and len(code) == 6:
            return code, c.get('short_name') or ''
    return None, None


def core_title(title):
    # 去掉 “公司简称:” 前缀
    t = title.strip()
    m = re.match(r'^([^:：]{1,14})[:：](.+)$', t)
    if m and ('：' in t or ':' in t): return m.group(2).strip()
    return t


def classify(title, columns=''):
    t = title.strip(); core = core_title(t); txt = core + ' ' + columns
    if any(w in core for w in ADVISOR_WORDS): return None
    # explicit non-M&A noise: patents, credit ratings, passive 1% stake changes, asset retirement, tax follow-ups
    if any(w in core for w in ['取得发明专利', '发明专利证书', '取得专利', '专利证书', '权益变动触及', '权益变动达到', '信用评级', '资信评级', '评级机构', '报废处置', '报废', '税务事项', '限售股上市流通', '解除限售', '股东权益变动', '部分发生变动', '个别成员退出']): return None
    strong_major = bool(MAJOR_RE.search(core)); strong_control = bool(CONTROL_RE.search(core))
    neg_hit = [w for w in EXCLUDE_WORDS if w in core]
    if neg_hit and not (strong_major or strong_control): return None
    if any(w in core for w in ['业绩承诺补偿股份回购注销', '股权激励计划', '限制性股票', '股票期权', '重大合同', '日常关联交易', '投资者关系活动记录表', '吸收合并全资子公司', '吸收合并所涉', '拍卖处置']): return None
    # Selling listed shares by controlling shareholders is shareholder-level transfer, NOT corporate divestiture
    shareholder_share_sale = bool(re.search(r'(控股股东|实际控制人|持股5%以上股东|股东).{0,28}(协议转让|转让).{0,18}(公司)?(部分)?股份', core)) or ('股东' in core and '协议转让' in core and not any(w in core for w in ['收购', '购买资产', '出售资产']))
    if strong_control: cat = 'control'
    elif strong_major and not shareholder_share_sale: cat = 'major'
    elif shareholder_share_sale: cat = 'equity_transfer'
    elif ACQ_RE.search(core): cat = 'acquisition'
    elif DIV_RE.search(core): cat = 'divestiture'
    elif EQ_RE.search(core): cat = 'equity_transfer'
    else: return None
    if cat == 'acquisition' and ('对子公司增资' in core or '向子公司增资' in core or '对全资子公司增资' in core) and not re.search(r'收购|购买|受让', core): return None
    if cat == 'equity_transfer' and not re.search(r'协议转让|公开征集转让|股份转让', core): return None
    if cat in ('acquisition', 'divestiture') and any(w in core for w in ['购买理财', '理财产品', '购买结构性存款']): return None
    # stage: explicit first-disclosure anchors > progress > revision > default first disclosure
    if any(w in core for w in TERMINATE) and not ('取消' in core and '募集配套资金' in core): stage = 'termination'
    elif any(w in core for w in ['修订', '补充', '更正', '回复', '二次']) or ('取消' in core and '募集配套资金' in core): stage = 'revise'
    elif any(w in core for w in PROGRESS): stage = 'progress'
    elif '摘要' in core and re.search(r'要约收购报告书|收购报告书', core): stage = 'new'
    elif any(w in core for w in ['草案', '预案', '提示性公告', '首次公告', '意向', '筹划', '拟收购', '拟购买', '拟出售', '拟转让', '拟受让', '拟取得', '拟通过', '签署', '签订', '继续收购']): stage = 'new'
    else: stage = 'new'
    return {'category': cat, 'stage': stage, 'core': core}


def title_score(core, cat, stage):
    s = len(core) * -0.02
    if any(w in core for w in ['重大资产购买', '重大资产出售', '重大资产重组', '要约收购报告书', '发行股份购买资产', '发行股份及支付现金购买资产']): s += 12
    if any(w in core for w in ['收购报告书', '控制权', '要约收购', '实际控制人']): s += 7
    if any(w in core for w in ['报告书', '预案', '草案']): s += 5
    if stage == 'new': s += 3
    if any(w in core for w in ['进展', '完成', '过户', '提示性', '修订', '摘要', '核查', '说明']): s -= 3
    return s


def notify_event(ev, topic, dry=False):
    if not topic: return False, 'no topic configured'
    pri = 5 if ev['priority'] == 'high' and ev['stage'] == 'new' else (4 if ev['priority'] == 'high' else 3)
    if ev['category'] == 'control' and '要约' in ev['title']: pri = 5
    tags = {'major': ['classical_building', 'rotating_light'], 'control': ['key', 'rotating_light'], 'acquisition': ['handshake'], 'divestiture': ['package'], 'equity_transfer': ['label']}.get(ev['category'], ['bell'])
    msg = f"{ev['name']}（{ev['code']}）\n{ev['title']}\n公告时间 {ev['first_time'][5:16]}　|　{CATS[ev['category']]['label']} · {STAGE_LABEL.get(ev['stage'], ev['stage'])}\n点击查看公告原文。仅为公开信息提醒，不构成投资建议。"
    payload = {'topic': topic, 'title': f"并购雷达｜{CATS[ev['category']]['label']}｜{ev['name']}", 'message': msg, 'click': ev['url'], 'priority': pri, 'tags': tags}
    if dry: return True, json.dumps(payload, ensure_ascii=False)
    req = urllib.request.Request('https://ntfy.sh', data=json.dumps(payload, ensure_ascii=False).encode('utf-8'), headers={'Content-Type': 'application/json; charset=utf-8', 'User-Agent': 'lowprice-ma-radar/1.0'}, method='POST')
    try:
        r = urllib.request.urlopen(req, timeout=15); return 200 <= r.status < 300, 'HTTP ' + str(r.status)
    except Exception as e:
        return False, str(e)


STAGE_LABEL = {'new': '首次披露', 'progress': '进展', 'termination': '终止/失败', 'revise': '修订/补充'}


def render(events, last_checked):
    ordered = sorted(events, key=lambda e: (e.get('last_time') or '', e.get('first_time') or ''), reverse=True)
    # cap PWA payload to 180 recent events; state keeps more
    public = []
    for e in ordered[:180]:
        public.append({k: e.get(k) for k in ['id', 'code', 'name', 'category', 'category_label', 'priority', 'stage', 'stage_label', 'title', 'first_time', 'last_time', 'docs', 'url', 'alerted']})
    counts = {k: sum(1 for e in ordered if e['category'] == k) for k in CATS}
    high_new = sum(1 for e in ordered if e['priority'] == 'high' and e['stage'] == 'new')
    data = {'updated_at': last_checked, 'total': len(ordered), 'counts': counts, 'high_new': high_new, 'events': public, 'categories': {k: {'label': v['label'], 'priority': v['priority'], 'icon': v['icon']} for k, v in CATS.items()}, 'disclaimer': '仅汇总公开公告线索，不构成投资建议；交易能否完成、作价与影响需阅读原文。'}
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    MOBILE.mkdir(exist_ok=True, parents=True); CACHE.mkdir(exist_ok=True, parents=True)
    changed = True
    old = (MOBILE / 'ma.json').read_text(encoding='utf-8') if (MOBILE / 'ma.json').exists() else ''
    if old == raw: changed = False
    if changed:
        (MOBILE / 'ma.json').write_text(raw, encoding='utf-8')
        (MOBILE / 'ma.js').write_text('window.__MA_DATA__=' + raw + ';', encoding='utf-8')
    return len(ordered), high_new, changed


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--seed', action='store_true'); ap.add_argument('--hours', type=float, default=36.0, help='seed lookback hours'); ap.add_argument('--max-pages', type=int, default=120); ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--no-notify', action='store_true'); args = ap.parse_args()
    state = {'events': [], 'seen': [], 'last_checked': None}
    if STATE.exists():
        try: state = json.loads(STATE.read_text(encoding='utf-8'))
        except Exception: pass
    events = {e['id']: e for e in state.get('events', [])}; seen_order = list(state.get('seen', [])); seen = set(seen_order); orig_seen = set(seen)
    topic = os.environ.get('NTFY_TOPIC', '').strip()
    now = now_cst(); cutoff = now - timedelta(hours=args.hours)
    processed = material = created = pushed = 0; new_alert_events = []
    for page in range(1, args.max_pages + 1):
        try: lst = api_page(page)
        except Exception as e:
            print('WARN fetch page', page, e, flush=True); break
        if not lst: break
        hit_seen = False
        for item in lst:
            aid = item.get('art_code');
            if not aid: continue
            if aid in orig_seen:
                hit_seen = True; continue
            dt_s = item.get('display_time') or (item.get('notice_date') or '')[:19]
            try: dt = parse_dt(dt_s)
            except Exception: continue
            if args.seed and dt < cutoff: continue
            seen.add(aid); seen_order.append(aid); processed += 1
            code, name = pick_stock(item)
            if not code: continue
            cols = ','.join((c.get('column_name') or '') for c in (item.get('columns') or []))
            title = (item.get('title') or '').strip()
            cls = classify(title, cols)
            if not cls: continue
            material += 1
            cat = cls['category']; stage = cls['stage']; core = cls['core']; iso = dt.isoformat(timespec='seconds')
            # find active event for same stock/category within 20 days
            ev = None
            for e in events.values():
                if e['code'] == code and e['category'] == cat:
                    try:
                        age = (dt - datetime.fromisoformat(e['last_time'])).total_seconds()
                    except Exception: age = 999999
                    if abs(age) <= 20 * 86400: ev = e; break
            url = f'https://data.eastmoney.com/notices/detail/{code}/{aid}.html'
            if ev is None:
                eid = f'{code}_{cat}_{dt.strftime("%Y%m%d")}_{aid[-6:]}'
                ev = {'id': eid, 'code': code, 'name': name, 'category': cat, 'priority': CATS[cat]['priority'], 'title': core, 'title_score': title_score(core, cat, stage), 'stage': stage, 'first_time': iso, 'last_time': iso, 'docs': 1, 'url': url, 'alerted': False, 'art_codes': [aid]}
                events[eid] = ev; created += 1
                if stage == 'new' and cat in ('major', 'control', 'acquisition', 'divestiture'):
                    if args.seed:
                        ev['alerted'] = True; ev['seeded'] = True
                    elif not ev.get('alerted'):
                        new_alert_events.append(ev)
            else:
                if aid not in ev.get('art_codes', []):
                    ev['docs'] = int(ev.get('docs', 0)) + 1; ev.setdefault('art_codes', []).append(aid)
                if iso < ev['first_time']: ev['first_time'] = iso; ev['url'] = url
                if iso > ev['last_time']: ev['last_time'] = iso
                if stage == 'new' and (ev.get('stage') != 'new' or dt >= datetime.fromisoformat(ev['first_time'])):
                    # a substantive first-disclosure document upgrades a progress-only stub; newest clear title wins among new docs
                    sc = title_score(core, cat, stage)
                    if ev.get('stage') != 'new' or sc >= ev.get('title_score', -999):
                        ev['title'] = core; ev['title_score'] = sc; ev['url'] = url; ev['stage'] = 'new'
                    if args.seed: ev['alerted'] = True; ev['seeded'] = True
                    elif not ev.get('alerted'): new_alert_events.append(ev)
                if stage == 'termination' and iso >= ev['last_time']:
                    if title_score(core, cat, stage) + 2 >= ev.get('title_score', -999):
                        ev['title'] = core; ev['stage'] = 'termination'
        if hit_seen: break
        if args.seed and lst:
            oldest = lst[-1].get('display_time') or ''
            try:
                if parse_dt(oldest) < cutoff: break
            except Exception: pass
        time.sleep(0.12)
    # labels & retention
    for ev in events.values():
        ev['category_label'] = CATS[ev['category']]['label']; ev['stage_label'] = STAGE_LABEL.get(ev['stage'], ev['stage']); ev.pop('art_codes', None)
    # retain 30 days for state (display latest 180)
    cutoff_keep = (now - timedelta(days=30)).isoformat()
    events = {k: v for k, v in events.items() if v.get('last_time', '') >= cutoff_keep}
    # alerts: first-disclosure events only; retry any previously unsent alert (e.g. transient network failure)
    if not args.seed and not args.no_notify:
        pending = [e for e in events.values() if e.get('stage') == 'new' and e.get('priority') in ('high', 'medium') and not e.get('alerted') and not e.get('seeded')]
        pending.sort(key=lambda e: e.get('first_time', ''))
        for ev in pending:
            ok, info = notify_event(ev, topic, dry=args.dry_run)
            print('NOTIFY', ev['name'], ev['title'], '->', ok, info, flush=True)
            if ok: ev['alerted'] = True; pushed += 1
    # Only data-changing runs should alter tracked files. Use latest event time, not the volatile wall clock.
    last_checked = max([e.get('last_time', '') for e in events.values()] + [state.get('last_checked') or now.isoformat(timespec='seconds')])
    state_out = {'version': 1, 'last_checked': last_checked, 'events': list(events.values()), 'seen': seen_order[-30000:]}
    STATE.parent.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(state_out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    total, high_new, changed = render(list(events.values()), last_checked)
    print(json.dumps({'processed': processed, 'material_docs': material, 'events_created': created, 'alerts_sent': pushed, 'total_events': total, 'high_new': high_new, 'output_changed': changed, 'seed': args.seed, 'dry_run': args.dry_run}, ensure_ascii=False), flush=True)

if __name__ == '__main__': main()
