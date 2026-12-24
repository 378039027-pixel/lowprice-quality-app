#!/usr/bin/env python3
"""每日收盘后更新：行情→市场状态→候选扩权复权位置→评分→HTML/Markdown。
用法：python3 update_daily.py [--offline] [--refresh-positions N]
默认每天刷新按“非低位得分”排序的前 N=320 只的乘法后复权位置；已有其余缓存保留。
基本面为季报数据，按最新缓存；新报告季运行 refresh_financials.py。
"""
import os, sys, json, time, math, traceback, argparse, urllib.request, urllib.parse
from pathlib import Path
from datetime import datetime, date, timedelta
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts')); sys.path.insert(0, str(ROOT / 'vendor'))
import score_engine as se
import render_dashboard as rd
CACHE = ROOT / 'cache'; LOGS = ROOT / 'logs'; LOGS.mkdir(exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://gu.qq.com/'}


def log(msg):
    line = datetime.now().strftime('%Y-%m-%d %H:%M:%S') + ' ' + str(msg)
    print(line, flush=True)
    with open(LOGS / 'update.log', 'a', encoding='utf-8') as f: f.write(line + '\n')


def get_json(url, timeout=20, headers=None, retries=3):
    err = None
    for i in range(retries):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=timeout).read().decode('utf-8'))
        except Exception as e:
            err = e; time.sleep(0.7 * (i + 1))
    raise err


def latest_fundamentals():
    fs = sorted(CACHE.glob('fundamentals_*.json'))
    if not fs: raise RuntimeError('缺基本面缓存')
    p = fs[-1]; return p, json.loads(p.read_text(encoding='utf-8'))


def fetch_regime():
    last = None
    for host, path in [('https://ifzq.gtimg.cn/appstock/app/fqkline/get', '/appstock'), ('https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get', '/ifzqgtimg')]:
        try:
            # explicit paths below
            base = 'https://ifzq.gtimg.cn/appstock/app/fqkline/get' if 'ifzq.gtimg.cn' in host else 'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get'
            j = get_json(base + '?' + urllib.parse.urlencode({'param': 'sh000300,day,,,300,'}))
            d = j['data']['sh000300']; key = 'day' if 'day' in d else [k for k in d if isinstance(d[k], list) and k.endswith('day')][0]
            rows = d[key]; closes = [float(x[2]) for x in rows if len(x) > 2 and x[2]]
            if len(closes) < 201: raise RuntimeError('index bars insufficient')
            c = closes[-1]; ma20 = sum(closes[-20:]) / 20; ma60 = sum(closes[-60:]) / 60; ma200 = sum(closes[-200:]) / 200; mom20 = c / closes[-21] - 1
            reg = se.market_regime(c, ma20, ma60, ma200, mom20)
            return {**reg, 'index': '沪深300', 'index_close': c, 'ma20': round(ma20, 2), 'ma60': round(ma60, 2), 'ma200': round(ma200, 2), 'mom20_pct': round(mom20 * 100, 2), 'index_date': rows[-1][0]}
        except Exception as e:
            last = e
    raise last


def fetch_quotes(universe):
    rows = universe['rows'] if isinstance(universe, dict) else universe
    quotes = {}; B = 70
    for i in range(0, len(rows), B):
        batch = rows[i:i + B]
        q = ','.join(('sh' if r['code'].startswith('6') else 'sz') + r['code'] for r in batch)
        err = None
        for att in range(4):
            try:
                raw = urllib.request.urlopen(urllib.request.Request('https://qt.gtimg.cn/q=' + q, headers=UA), timeout=25).read().decode('gbk', 'replace'); err = None; break
            except Exception as e:
                err = e; time.sleep(1 + att)
        if err: log('WARN quotes batch %d failed: %s' % (i, err)); continue
        for line in raw.split(';'):
            if '="' not in line: continue
            key, val = line.strip().split('="', 1); p = val.rstrip('"').split('~')
            if len(p) < 54: continue
            def f(idx):
                try: return float(p[idx])
                except Exception: return None
            quotes[p[2]] = {'price': f(3), 'prev_close': f(4), 'high': f(33), 'low': f(34), 'volume_lots': f(36), 'amount_wan': f(37), 'time': p[30], 'pe': f(39), 'pb_quote': f(46)}
        time.sleep(0.08)
    return quotes


def refresh_positions(pos, prelim_codes):
    """只刷新高潜力候选的乘法后复权位置；单会话限速，失败保留旧值。"""
    try:
        import baostock as bs
    except Exception as e:
        log('WARN baostock unavailable: %s' % e); return pos, 0
    lg = bs.login()
    if lg.error_code != '0': log('WARN baostock login ' + str(lg.error_msg)); return pos, 0
    updated = 0; t0 = time.time()
    try:
        for i, code in enumerate(prelim_codes):
            bs_code = ('sh.' if code.startswith('6') else 'sz.') + code
            ok = False; m = []; d = []
            for att in range(2):
                try:
                    rs = bs.query_history_k_data_plus(bs_code, 'date,open,high,low,close', start_date='1990-01-01', end_date=date.today().isoformat(), frequency='m', adjustflag='1'); m = []
                    while rs.error_code == '0' and rs.next(): m.append(rs.get_row_data())
                    rs2 = bs.query_history_k_data_plus(bs_code, 'date,open,high,low,close', start_date=date.today().replace(day=1).isoformat(), end_date=date.today().isoformat(), frequency='d', adjustflag='1'); d = []
                    while rs2.error_code == '0' and rs2.next(): d.append(rs2.get_row_data())
                    rows = [x for x in m + d if len(x) >= 5 and x[3] and x[4]]
                    if rows and d and d[-1][4]:
                        lo = min(rows, key=lambda x: float(x[3])); last = d[-1]; ratio = float(last[4]) / float(lo[3])
                        if ratio > 0 and lo[0]: pos[code] = {'ratio': ratio, 'first_month': m[0][0] if m else None, 'source': 'Baostock乘法后复权', 'updated_at': datetime.now().isoformat(timespec='seconds')}; updated += 1; ok = True; break
                except Exception as e:
                    time.sleep(0.8)
            if not ok: log('WARN position refresh failed %s' % code)
            if (i + 1) % 20 == 0: log('positions %d/%d updated=%d elapsed=%.0fs' % (i + 1, len(prelim_codes), updated, time.time() - t0))
    finally:
        try: bs.logout()
        except Exception: pass
    return pos, updated


def build_payload(cfg, data, pos, regime):
    mult, eff = se.effective_weights(cfg['base_weights'], regime['tilt'], cfg['auto_strength'])
    records = []; all_other = []
    for code, r in data['rows'].items():
        if code.startswith(('200','201','900')): continue
        if not (r.get('gm') is not None and r['gm'] > 0 and r.get('kf') is not None and r['kf'] > 0 and r.get('pe') and r['pe'] > 0 and r.get('pb') and r['pb'] > 0 and r.get('volume_lots') and r['volume_lots'] > 0 and r.get('roe') is not None and r['roe'] >= 8 and r.get('ocf') is not None and r['ocf'] > 0 and r.get('debt') is not None and r['debt'] <= 75): continue
        s = se.factor_scores(r, None)
        other = sum(eff[k] * s[k] for k in se.DIMS if k != 'position') / 100.0
        all_other.append((code, r['name'], other))
        if code not in pos: continue
        p = pos[code]
        if p.get('first_month') and p['first_month'] > '2023-11-30': continue  # 保守的上市满3年近似；不纳入次新股
        ratio = p.get('ratio')
        if not ratio or ratio <= 0: continue
        s2 = se.factor_scores(r, ratio); total = sum(eff[k] * s2[k] for k in se.DIMS) / 100.0
        records.append({'c': code, 'n': r['name'], 'price': r['price'], 'pe': r['pe'], 'pb': r['pb'], 'roe': r['roe'], 'rev': r['revg'], 'npg': r['npg'], 'ocf': r['ocfnp'], 'deduct': r['deduct'], 'debt': r['debt'], 'ratio': round(ratio, 6), 'source': p.get('source', ''), 'first_month': p.get('first_month'), 'total': round(total, 2), 's': [s2[k] for k in se.DIMS]})
    records.sort(key=lambda r: -r['total']); all_other.sort(key=lambda x: -x[2])
    # certification gap: highest upper bound among hard-eligible stocks without a verified position
    have = {r['c'] for r in records}
    maxupper = max([x[2] + eff['position'] for x in all_other if x[0] not in pos] + [0.0])
    return {'records': records, 'eligible': len(all_other), 'max_unverified_upper': round(maxupper, 2), 'effective_weights': {k: round(v, 2) for k, v in eff.items()}}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--offline', action='store_true', help='不联网，用已有缓存重算并渲染'); ap.add_argument('--refresh-positions', type=int, default=0, help='联网时刷新前N只高潜候选的真实复权位置；0=不刷新只沿用缓存')
    args = ap.parse_args()
    cfg = json.loads((ROOT / 'config' / 'weights.json').read_text(encoding='utf-8')); cfg.setdefault('top_n', 30)
    fun_path, data = latest_fundamentals()
    universe = json.loads((CACHE / 'scoring_universe.json').read_text())
    pos_path = CACHE / 'price_positions_latest.json'; pos = json.loads(pos_path.read_text()) if pos_path.exists() else {}
    market_path = CACHE / 'market_regime_latest.json'
    try:
        if args.offline:
            regime = json.loads(market_path.read_text())
        else:
            regime = fetch_regime(); market_path.write_text(json.dumps(regime, ensure_ascii=False, indent=1))
            log('regime %s' % regime)
    except Exception as e:
        log('WARN regime fallback cache: %s' % e); regime = json.loads(market_path.read_text())
    as_of = data.get('as_of', str(date.today()))
    if not args.offline:
        try:
            snap = fetch_quotes(universe); log('quotes fetched %d' % len(snap))
            qp = CACHE / 'quotes_latest.json'; qp.write_text(json.dumps(snap, ensure_ascii=False))
            times = [v['time'] for v in snap.values() if v.get('time')]
            if times:
                td = max(times)[:8]; as_of = td[:4] + '-' + td[4:6] + '-' + td[6:8]
            for code, r in data['rows'].items():
                q = snap.get(code)
                if not q or not q.get('price'): continue
                r['price'] = q['price']; r['volume_lots'] = q.get('volume_lots'); r['pe'] = q.get('pe'); r['pb'] = q['price'] / r['bps'] if r.get('bps') and r['bps'] > 0 else None
            # add daily marker file only when a new trading date arrives; keep base fundamentals file immutable
            latest = CACHE / 'fundamentals_latest.json'
            if as_of != data.get('as_of'):
                data['as_of'] = as_of
                latest.write_text(json.dumps(data, ensure_ascii=False))
                fun_path.write_text(json.dumps(data, ensure_ascii=False))  # migrate the day's snapshot file too
            else:
                fun_path.write_text(json.dumps(data, ensure_ascii=False))
        except Exception as e:
            log('WARN quote refresh failed, retaining cache: %s' % e)
    # prelim other scores to prioritise position refresh
    mult, eff = se.effective_weights(cfg['base_weights'], regime['tilt'], cfg['auto_strength'])
    prelim = []
    for code, r in data['rows'].items():
        if code.startswith(('200','201','900')): continue
        if not (r.get('gm') is not None and r['gm'] > 0 and r.get('kf') is not None and r['kf'] > 0 and r.get('pe') and r['pe'] > 0 and r.get('pb') and r['pb'] > 0 and r.get('volume_lots') and r['volume_lots'] > 0 and r.get('roe') is not None and r['roe'] >= 8 and r.get('ocf') is not None and r['ocf'] > 0 and r.get('debt') is not None and r['debt'] <= 75): continue
        s = se.factor_scores(r, None); other = sum(eff[k] * s[k] for k in se.DIMS if k != 'position') / 100.0
        # favour names without cache first but still refresh highest potential daily
        prelim.append((other, code))
    prelim.sort(reverse=True)
    if args.refresh_positions > 0 and not args.offline:
        todo = [code for _, code in prelim[:args.refresh_positions]]
        pos, n = refresh_positions(pos, todo); log('positions refreshed %d' % n)
        pos_path.write_text(json.dumps(pos, ensure_ascii=False))
    built = build_payload(cfg, data, pos, regime)
    payload = {'as_of': as_of, 'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'regime': regime, 'config': cfg, 'records': built['records'], 'meta': {'eligible': built['eligible'], 'max_unverified_upper': built['max_unverified_upper']}}
    (CACHE / 'dashboard_payload.json').write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    rd.render(payload)
    # Mobile PWA data feed (kept inside runtime dir so launchd does not need Documents access)
    mobile = ROOT.parents[1] / 'mobile'
    if mobile.exists():
        raw_json = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
        (mobile / 'data.json').write_text(raw_json, encoding='utf-8')
        (mobile / 'data.js').write_text('window.__STOCK_DATA__=' + raw_json + ';', encoding='utf-8')
    T = payload['records'][min(cfg['top_n'], len(payload['records'])) - 1]['total'] if payload['records'] else 0
    log('rendered as_of=%s records=%d top30_cutoff=%.2f unverified_upper_bound=%.2f certified=%s' % (as_of, len(payload['records']), T, built['max_unverified_upper'], built['max_unverified_upper'] < T))

if __name__ == '__main__':
    try:
        main()
    except Exception:
        log('ERROR ' + traceback.format_exc()); sys.exit(1)
