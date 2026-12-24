#!/usr/bin/env python3
"""低位优质股动态权重评分引擎（纯标准库）。所有规则公开、确定、可复算。"""
import math

DIMS = ["position", "valuation", "roe", "cash", "growth", "safety"]
LABELS = {
    "position": "低位程度", "valuation": "估值吸引力", "roe": "盈利能力",
    "cash": "利润含金量", "growth": "成长性", "safety": "财务安全",
}
DEFAULT_CONFIG = {
    "base_weights": {"position": 25, "valuation": 15, "roe": 15, "cash": 15, "growth": 20, "safety": 10},
    "auto_strength": 1.0,
    "top_n": 30,
}


def clip(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def factor_scores(r, ratio):
    """输入单股最新财务指标和不复权/后复权一致的价格低位比值，输出六项0-100分。"""
    if ratio is not None and ratio > 0:
        position = 100.0 * math.exp(-math.log(2.0) * max(ratio - 1.0, 0.0) / 1.50)
    else:
        position = 0.0
    pe, pb = r.get("pe"), r.get("pb")
    if pe is not None and pe > 0 and pb is not None and pb > 0:
        pe_s = clip((40.0 - pe) / 32.0 * 100.0)
        pb_s = clip((6.0 - pb) / 5.2 * 100.0)
        valuation = 0.5 * pe_s + 0.5 * pb_s
    else:
        valuation = 0.0
    roe = r.get("roe")
    roe_s = clip((roe - 5.0) / 20.0 * 100.0) if roe is not None else 0.0
    gm, kf, dd, cc = r.get("gm"), r.get("kf"), r.get("deduct"), r.get("ocfnp")
    if gm is not None and gm > 0 and kf is not None and kf > 0 and dd is not None and cc is not None:
        deduct_s = clip((dd - 0.5) / 0.5 * 100.0)
        ocf_s = clip((cc - 0.3) / 0.7 * 100.0)
        cash = 0.5 * deduct_s + 0.5 * ocf_s
    else:
        cash = 0.0
    revg, npg = r.get("revg"), r.get("npg")
    rev_s = clip((revg + 10.0) / 40.0 * 100.0) if revg is not None else 0.0
    np_s = clip((npg + 20.0) / 100.0 * 100.0) if npg is not None else 0.0
    growth = 0.6 * rev_s + 0.4 * np_s
    debt = r.get("debt")
    safety = clip((80.0 - debt) / 60.0 * 100.0) if debt is not None else 0.0
    return {"position": round(position, 2), "valuation": round(valuation, 2), "roe": round(roe_s, 2),
            "cash": round(cash, 2), "growth": round(growth, 2), "safety": round(safety, 2)}


def market_regime(close, ma20, ma60, ma200, mom20):
    """0-100风险偏好：越高越强；只用指数趋势与20日动量，不做预测。"""
    risk = (50.0 + 22.0 * math.tanh((close / ma200 - 1.0) / 0.06)
            + 15.0 * math.tanh((close / ma60 - 1.0) / 0.04)
            + 8.0 * math.tanh((close / ma20 - 1.0) / 0.03)
            + 5.0 * math.tanh(mom20 / 0.05))
    risk = clip(risk)
    tilt = (50.0 - risk) / 50.0  # >0 偏弱/防御，<0 偏强/进攻
    if risk < 35:
        label = "偏冷·防御"
    elif risk < 45:
        label = "偏弱"
    elif risk <= 55:
        label = "中性"
    elif risk <= 70:
        label = "偏强"
    else:
        label = "偏热·进攻"
    return {"risk_score": round(risk, 2), "tilt": round(tilt, 4), "label": label}


def effective_weights(base, tilt, strength=1.0):
    """有限动态倾斜：偏弱时加低位/估值/现金/安全、减成长；偏强反向。最大相对±30%。"""
    m = {
        "position": 1.0 + 0.20 * tilt,
        "valuation": 1.0 + 0.10 * tilt,
        "roe": 1.0,
        "cash": 1.0 + 0.30 * tilt,
        "growth": 1.0 - 0.30 * tilt,
        "safety": 1.0 + 0.30 * tilt,
    }
    s = clip(float(strength), 0.0, 1.0)
    m = {k: 1.0 + s * (v - 1.0) for k, v in m.items()}
    raw = {k: max(0.0, float(base.get(k, 0.0))) * m[k] for k in DIMS}
    total = sum(raw.values())
    if total <= 0:
        raw = {k: DEFAULT_CONFIG["base_weights"][k] for k in DIMS}
        total = sum(raw.values())
        m = {k: 1.0 for k in DIMS}
    eff = {k: raw[k] / total * 100.0 for k in DIMS}
    return m, eff


def weighted_score(subscores, weights):
    """weights之和可以是100或1；自动归一化。"""
    tot = sum(weights.get(k, 0.0) for k in DIMS)
    if tot <= 0:
        return 0.0
    return sum(subscores.get(k, 0.0) * weights.get(k, 0.0) for k in DIMS) / tot
