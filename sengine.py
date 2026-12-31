"""
Monthly ATM straddle backtest engine (Indian index monthly options, 1-min data).

Reuses the strangle engine's Cycle (wide minute matrices, 3-bar median filter), slippage and
Indian charges. Adds: synthetic-ATM strike pick, series-start entry, per-leg stop losses,
re-centering adjustments, iron-fly wings and long (bought) straddles.

Conventions
- P&L in index points per 1 unit qty.
- ATM strike = strike (multiple of 100) with the smallest |CE - PE| price at the entry bar
  (synthetic ATM, i.e. the forward), searched within +/-3% of spot.
- Entry 'series' = 10:00 on the first trading day after the previous monthly expiry.
  Numeric entry = 10:00 on the trading day whose calendar DTE is closest to it.
- Exit = 15:15 on the first trading day with DTE <= exit_dte (0 = expiry day 15:15).
- Stops / targets / adjustments are checked every minute.
"""
import sys, os
import numpy as np, pandas as pd
from dataclasses import dataclass
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bt'))
from engine import Cycle, slip, charges_points  # noqa: E402

NAKED_MARGIN = 0.12


@dataclass
class SV:
    name: str
    side: str = 'short'          # 'short' or 'long'
    entry: object = 'series'     # 'series' or calendar DTE (int)
    exit_dte: int = 0
    pt: float = None             # profit target, fraction of entry premium
    sl: float = None             # combined stop, loss >= sl * entry premium
    leg_sl: float = None         # per-leg stop: leg price >= (1+leg_sl) * its entry price
    to_cost: bool = False        # after one leg stops, move the other leg's stop to its entry price
    adj: float = None            # re-center when spot moves >= adj (fraction) from the strike
    max_adj: int = 4
    wing: float = None           # iron fly: buy wings at strike*(1 -/+ wing)
    ivr_min: float = None
    ivr_max: float = None


def atm_col(cyc, i):
    spot = cyc.spot[i]
    best, bd = None, 1e18
    for c, j in cyc.colidx.items():
        if not c.startswith('CE'):
            continue
        k = int(c[2:])
        if abs(k / spot - 1) > 0.03:
            continue
        jp = cyc.colidx.get(f'PE{k}')
        if jp is None:
            continue
        pc, pp = cyc.P[i, j], cyc.P[i, jp]
        if np.isnan(pc) or np.isnan(pp) or pc < 1 or pp < 1:
            continue
        d = abs(pc - pp)
        if d < bd:
            bd, best = d, k
    return best


def wing_col(cyc, i, right, k):
    """nearest available strike to k for right, with a valid price."""
    best, bd = None, 1e18
    for c, j in cyc.colidx.items():
        if not c.startswith(right):
            continue
        kk = int(c[2:])
        px = cyc.P[i, j]
        if np.isnan(px) or px <= 0:
            continue
        if abs(kk - k) < bd:
            bd, best = abs(kk - k), kk
    return best


def entry_index(cyc, v, prev_exp):
    if v.entry == 'series':
        if prev_exp is not None:
            cand = [d for d in cyc.days if d > prev_exp]
            d = cand[0] if cand else None
        else:
            cand = [d for d in cyc.days if 26 <= cyc.day_dte[d] <= 36]
            d = min(cand, key=lambda x: abs(cyc.day_dte[x] - 31)) if cand else None
        if d is None:
            return None, None
    else:
        e = int(v.entry)
        cand = [d for d in cyc.days if cyc.day_dte[d] > v.exit_dte]
        if not cand:
            return None, None
        d = min(cand, key=lambda x: (abs(cyc.day_dte[x] - e), -cyc.day_dte[x]))
        if abs(cyc.day_dte[d] - e) > 5:   # same tolerance as the strangle study
            return None, None
    m = np.where((cyc.dates == d) & (cyc.tod >= 600))[0]
    if not len(m):
        return None, None
    return d, m[0]


CARRY = 0.065   # annual carry used for the put floor before expiry (forward ~ spot * (1 + r*T))


def apply_intrinsic_floor(cyc):
    """Deep ITM strikes often stop trading; their last price goes stale and can sit far below
    intrinsic value (e.g. 26 Mar 2020 expiry). Floor every price at intrinsic value:
    call >= S - K, put >= K - S*(1 + CARRY*T). On expiry day T = 0, i.e. cash-settlement value."""
    if getattr(cyc, 'floored', False):
        return
    S = np.asarray(cyc.spot, dtype=float)[:, None]
    T = np.asarray(cyc.dte, dtype=float)[:, None] / 365.0
    K = np.array([int(c[2:]) for c in cyc.cols], dtype=float)[None, :]
    is_put = np.array([c.startswith('PE') for c in cyc.cols])[None, :]
    floor = np.where(is_put, K - S * (1 + CARRY * T), S - K)
    floor = np.where(np.isnan(floor), 0, np.maximum(floor, 0))
    P = cyc.P
    cyc.P_raw = P
    cyc.P = np.where(np.isnan(P), P, np.maximum(P, floor))
    cyc.floored = True


def simulate(cyc, v: SV, prev_exp=None, ivr_by_day=None):
    apply_intrinsic_floor(cyc)
    d0, i0 = entry_index(cyc, v, prev_exp)
    if i0 is None:
        return None
    if v.ivr_min is not None or v.ivr_max is not None:
        ivr = (ivr_by_day or {}).get(d0)
        if ivr is None:
            return None
        if (v.ivr_min is not None and ivr < v.ivr_min) or (v.ivr_max is not None and ivr >= v.ivr_max):
            return {'skipped': True, 'entry': str(d0.date()), 'ivr': ivr}
    iexit = cyc.exit_index(v.exit_dte, i0)
    if iexit is None:
        return None
    P, spot = cyc.P, cyc.spot
    s = -1 if v.side == 'short' else 1

    K = atm_col(cyc, i0)
    if K is None:
        return None
    legs = {'pe': [cyc.colidx[f'PE{K}'], s], 'ce': [cyc.colidx[f'CE{K}'], s]}
    width = None
    if v.wing:
        kp = wing_col(cyc, i0, 'PE', round(K * (1 - v.wing) / 100) * 100)
        kc = wing_col(cyc, i0, 'CE', round(K * (1 + v.wing) / 100) * 100)
        if kp is None or kc is None or kp >= K or kc <= K:
            return None
        legs['lpe'] = [cyc.colidx[f'PE{kp}'], -s]
        legs['lce'] = [cyc.colidx[f'CE{kc}'], -s]
        width = max(K - kp, kc - K)
    for k, (j, sg) in legs.items():
        if np.isnan(P[i0, j]):
            return None

    cost = 0.0
    entry_px, open_ = {}, {}
    for k, (j, sg) in legs.items():
        px = P[i0, j]
        entry_px[k] = px
        open_[k] = True
        cost += slip(px) + charges_points(px, 'sell' if sg < 0 else 'buy', cyc.dates[i0])
    credit = sum(-sg * entry_px[k] for k, (j, sg) in legs.items())   # >0 short, <0 long (debit)
    basis = abs(credit)
    stop_px = {}
    if v.leg_sl is not None and s < 0:
        for k in ('pe', 'ce'):
            stop_px[k] = entry_px[k] * (1 + v.leg_sl)
    entry_info = {'K': K, 'pe_in': float(entry_px['pe']), 'ce_in': float(entry_px['ce'])}
    if v.wing:
        entry_info.update(kp=kp, kc=kc, lpe_in=float(entry_px['lpe']), lce_in=float(entry_px['lce']))

    realized = 0.0
    cur_K = K
    cps = sorted(cyc.day_close_idx[d] for d in cyc.days if d in cyc.day_close_idx and i0 < cyc.day_close_idx[d] < iexit)
    cps_set = np.array(cps, dtype=int)
    daily = []          # (date, pnl net of costs so far)
    events = []
    adjustments = 0
    cur = i0
    reason = 'time'
    exit_i = iexit
    leg_exit_px = {}

    def open_pnl(rng):
        tot = np.zeros(len(rng))
        for k, (j, sg) in legs.items():
            if open_[k]:
                tot += sg * (P[rng, j] - entry_px[k])
        return tot

    while True:
        rng = np.arange(cur + 1, iexit + 1)
        if not len(rng):
            break
        pnl = realized + open_pnl(rng)
        # candidate events: (first index, kind, payload)
        cands = []
        if v.pt is not None:
            h = np.where(pnl >= v.pt * basis)[0]
            if len(h):
                cands.append((h[0], 'pt', None))
        if v.sl is not None:
            h = np.where(pnl <= -v.sl * basis)[0]
            if len(h):
                cands.append((h[0], 'sl', None))
        for k, sp in stop_px.items():
            if open_[k]:
                h = np.where(P[rng, legs[k][0]] >= sp)[0]
                if len(h):
                    cands.append((h[0], 'leg', k))
        if v.adj is not None and adjustments < v.max_adj:
            mv = np.abs(spot[rng] / cur_K - 1) >= v.adj
            dte_ok = np.array([cyc.day_dte[d] for d in cyc.dates[rng]]) > 1
            h = np.where(mv & dte_ok)[0]
            if len(h):
                cands.append((h[0], 'adj', None))
        # record daily marks up to the event (or to the end)
        stop_at = min(c[0] for c in cands) if cands else len(rng) - 1
        seg_end = rng[stop_at]
        for cp in cps_set[(cps_set > cur) & (cps_set < seg_end)]:
            daily.append((cyc.dates[cp], float(pnl[cp - cur - 1]) - cost))
        if not cands:
            break
        idx, kind, payload = min(cands, key=lambda c: (c[0], 0 if c[1] in ('pt', 'sl') else 1))
        b = rng[idx]
        if kind in ('pt', 'sl'):
            exit_i, reason = b, kind
            break
        if kind == 'leg':
            j, sg = legs[payload]
            px = P[b, j]
            realized += sg * (px - entry_px[payload])
            cost += slip(px) + charges_points(px, 'buy' if sg < 0 else 'sell', cyc.dates[b])
            open_[payload] = False
            leg_exit_px[payload] = float(px)
            events.append({'ts': str(cyc.ts[b])[:16], 'type': 'leg_sl', 'leg': payload, 'px': round(float(px), 2)})
            other = 'ce' if payload == 'pe' else 'pe'
            if open_[other] and v.to_cost:
                stop_px[other] = entry_px[other]
            if not any(open_[k] for k in ('pe', 'ce')):
                exit_i, reason = b, 'leg_sl'
                break
            cur = b
            continue
        if kind == 'adj':
            # close everything open, sell a fresh ATM straddle
            newK = atm_col(cyc, b)
            if newK is None or newK == cur_K:
                adjustments += 1   # avoid infinite loop; count as an attempt
                cur = b
                continue
            for k, (j, sg) in legs.items():
                if open_[k]:
                    px = P[b, j]
                    realized += sg * (px - entry_px[k])
                    cost += slip(px) + charges_points(px, 'buy' if sg < 0 else 'sell', cyc.dates[b])
            legs = {'pe': [cyc.colidx[f'PE{newK}'], s], 'ce': [cyc.colidx[f'CE{newK}'], s]}
            for k, (j, sg) in legs.items():
                px = P[b, j]
                entry_px[k] = px
                open_[k] = True
                cost += slip(px) + charges_points(px, 'sell' if sg < 0 else 'buy', cyc.dates[b])
            events.append({'ts': str(cyc.ts[b])[:16], 'type': 'adj', 'from': int(cur_K), 'to': int(newK)})
            cur_K = newK
            adjustments += 1
            cur = b
            continue

    # final exit of whatever is still open
    exit_px, raw_exit = {}, {}
    for k, (j, sg) in legs.items():
        if open_[k]:
            px = P[exit_i, j]
            exit_px[k] = float(px)
            raw_exit[k] = float(cyc.P_raw[exit_i, j])
            realized += sg * (px - entry_px[k])
            cost += slip(px) + charges_points(px, 'buy' if sg < 0 else 'sell', cyc.dates[exit_i])
    gross = realized
    net = gross - cost
    daily = [x for x in daily if x[0] < cyc.dates[exit_i]]
    daily.append((cyc.dates[exit_i], float(net)))
    spot0, spot1 = spot[i0], spot[exit_i]
    path = spot[i0:exit_i + 1]
    if v.wing:
        margin = width
    elif s > 0:
        margin = basis
    else:
        margin = NAKED_MARGIN * spot0
    return {
        'expiry': str(cyc.expiry.date()), 'entry': str(d0.date()), 'exit': str(cyc.dates[exit_i].date()),
        'entry_ts': str(cyc.ts[i0])[:16], 'exit_ts': str(cyc.ts[exit_i])[:16],
        'entry_dte': cyc.day_dte[d0], 'exit_dte': cyc.day_dte[cyc.dates[exit_i]],
        'days': int((cyc.dates[exit_i] - d0).days),
        'K': int(K), 'spot0': round(float(spot0), 1), 'spot1': round(float(spot1), 1),
        'move_pct': round(float(spot1 / spot0 - 1) * 100, 2),
        'max_up': round(float(np.nanmax(path) / spot0 - 1) * 100, 2),
        'max_dn': round(float(np.nanmin(path) / spot0 - 1) * 100, 2),
        'credit': round(float(credit), 2), 'gross': round(float(gross), 2), 'cost': round(float(cost), 2),
        'pnl': round(float(net), 2), 'reason': reason, 'events': events, 'n_adj': adjustments,
        'width': width, 'margin': round(float(margin), 2),
        'mtm': [(str(d.date()), round(p, 2)) for d, p in daily],
        'entry_info': {k: (round(x, 2) if isinstance(x, float) else x) for k, x in entry_info.items()},
        'exit_px': {k: round(x, 2) for k, x in exit_px.items()}, 'raw_exit_px': {k: round(x, 2) for k, x in raw_exit.items()}, 'leg_exit_px': leg_exit_px,
    }
