"""
45-21 DTE short strangle backtest engine (Indian index monthly options, 1-min data).

Per monthly expiry ("cycle") we load every 100-point strike, pivot to wide minute matrices
(close + delta), then simulate every variant on that cycle.

Conventions
- P&L in index points per 1 unit qty (multiply by lot qty for Rs).
- Entry: first bar >= 10:00 on the trading day whose calendar DTE is closest to entry_dte.
- Time exit: 15:15 on the first trading day with DTE <= exit_dte (exit_dte=0 -> expiry day 15:15).
- Profit target / stop loss checked every minute on the combined position value
  (3-bar rolling median filter on prices to ignore single bad ticks).
- Costs: slippage per leg per side = 0.5 pt + 0.5% of price, plus Indian statutory charges
  (STT, exchange txn, SEBI, stamp, GST, Rs20 brokerage/order), converted to points at qty=75.
"""
import numpy as np, pandas as pd, duckdb, json, sys, os
from dataclasses import dataclass, field, asdict

REF_QTY = int(os.environ.get("QTY", "75"))


def charges_points(price, side, date, qty=REF_QTY):
    """Statutory charges + brokerage for one leg order, in points per unit."""
    turnover = price * qty
    d = pd.Timestamp(date)
    if d < pd.Timestamp('2023-04-01'):
        stt = 0.0005
    elif d < pd.Timestamp('2024-10-01'):
        stt = 0.000625
    elif d < pd.Timestamp('2026-04-01'):
        stt = 0.001
    else:
        stt = 0.0015
    exch = 0.0005 if d < pd.Timestamp('2024-10-01') else 0.0003503
    brokerage = 20.0
    c = brokerage + turnover * exch + turnover * 1e-6
    gst = 0.18 * c
    tot = c + gst
    if side == 'sell':
        tot += turnover * stt
    else:
        tot += turnover * 0.00003
    return tot / qty


def slip(price):
    return 0.5 + 0.005 * price


@dataclass
class Variant:
    name: str
    delta: float = 0.16          # short strike |delta| (0.5 = straddle)
    entry_dte: int = 45
    exit_dte: int = 21
    pt: float = None             # profit target as fraction of credit (0.5 = 50%)
    sl: float = None             # stop: exit when loss >= sl * credit
    wing_delta: float = None     # iron condor long wings
    roll: bool = False           # roll untested side when tested |delta| >= roll_trigger
    roll_trigger: float = 0.30
    max_rolls: int = 2
    ivr_min: float = None        # enter only if IV rank >= this (0-100)
    ivr_max: float = None


class Cycle:
    def __init__(self, df, expiry):
        self.expiry = pd.Timestamp(expiry)
        df = df.sort_values('ts')
        df['col'] = df['r'] + df['strike'].astype(str)
        close = df.pivot_table(index='ts', columns='col', values='close', aggfunc='last')
        delta = df.pivot_table(index='ts', columns='col', values='delta', aggfunc='last')
        spot = df.groupby('ts')['spot'].median()
        dte = df.groupby('ts')['dte'].min()
        idx = close.index
        delta = delta.reindex(index=idx, columns=close.columns)
        # median filter (3 bars) on raw observations to kill single-tick spikes, then ffill
        close = close.ffill(limit=None)
        close = close.rolling(3, min_periods=1, center=True).median()
        delta = delta.ffill(limit=60)
        self.ts = idx
        self.cols = list(close.columns)
        self.colidx = {c: i for i, c in enumerate(self.cols)}
        self.P = close.values.astype(np.float64)
        self.D = delta.values.astype(np.float64)
        self.spot = spot.reindex(idx).ffill().values
        self.dte = dte.reindex(idx).ffill().values
        self.dates = pd.DatetimeIndex(idx.normalize())
        self.days = sorted(set(self.dates))
        self.day_dte = {d: (self.expiry - d).days for d in self.days}
        # per-day "close" bar index (last bar <= 15:15)
        self.day_close_idx = {}
        tod = idx.hour * 60 + idx.minute
        for d in self.days:
            m = np.where((self.dates == d) & (tod <= 15 * 60 + 15))[0]
            if len(m):
                self.day_close_idx[d] = m[-1]
        self.tod = np.asarray(tod)

    def entry_index(self, entry_dte):
        cand = [d for d in self.days if self.day_dte[d] >= max(entry_dte - 7, 22)]
        if not cand:
            return None, None
        d = min(cand, key=lambda x: (abs(self.day_dte[x] - entry_dte), -self.day_dte[x]))
        if abs(self.day_dte[d] - entry_dte) > 5:
            return None, None
        m = np.where((self.dates == d) & (self.tod >= 600))[0]
        if not len(m):
            return None, None
        return d, m[0]

    def exit_index(self, exit_dte, after_idx):
        after_day = self.dates[after_idx]
        cand = [d for d in self.days if d > after_day and self.day_dte[d] <= exit_dte]
        if not cand:
            return None
        d = cand[0]
        return self.day_close_idx.get(d)

    def pick(self, i, right, target):
        """column index of strike with |delta| closest to target at bar i (price must be >= 1)."""
        best, bd = None, 9
        for c, j in self.colidx.items():
            if not c.startswith(right):
                continue
            dl, px = self.D[i, j], self.P[i, j]
            if np.isnan(dl) or np.isnan(px) or px < 1:
                continue
            e = abs(abs(dl) - target)
            if e < bd:
                bd, best = e, j
        return best if bd < 0.08 else None

    def strike(self, j):
        return int(self.cols[j][2:])


def simulate(cyc: Cycle, v: Variant, ivr_by_day=None):
    d0, i0 = cyc.entry_index(v.entry_dte)
    if i0 is None:
        return None
    if ivr_by_day is not None and (v.ivr_min is not None or v.ivr_max is not None):
        ivr = ivr_by_day.get(d0)
        if ivr is None:
            return None
        if v.ivr_min is not None and ivr < v.ivr_min:
            return {'skipped': True, 'entry': str(d0.date()), 'ivr': ivr}
        if v.ivr_max is not None and ivr > v.ivr_max:
            return {'skipped': True, 'entry': str(d0.date()), 'ivr': ivr}
    iexit = cyc.exit_index(v.exit_dte, i0)
    if iexit is None:
        return None
    pe = cyc.pick(i0, 'PE', v.delta)
    ce = cyc.pick(i0, 'CE', v.delta)
    if pe is None or ce is None:
        return None
    legs = {'pe': [pe, -1], 'ce': [ce, -1]}   # [col, sign]  (-1 short, +1 long)
    if v.wing_delta:
        lp = cyc.pick(i0, 'PE', v.wing_delta)
        lc = cyc.pick(i0, 'CE', v.wing_delta)
        if lp is None or lc is None or cyc.strike(lp) >= cyc.strike(pe) or cyc.strike(lc) <= cyc.strike(ce):
            return None
        legs['lpe'] = [lp, 1]
        legs['lce'] = [lc, 1]
    P = cyc.P
    date0 = cyc.dates[i0]
    cost = 0.0     # slippage + charges in points
    realized = 0.0  # realized from rolled legs
    entry_px = {}
    for k, (j, s) in legs.items():
        px = P[i0, j]
        entry_px[k] = px
        cost += slip(px) + charges_points(px, 'sell' if s < 0 else 'buy', date0)
    credit = sum(-s * P[i0, j] for j, s in legs.values())
    open_val0 = credit  # positive credit received (net)

    def pos_val(rng):
        # value to close (positive = we pay)
        return sum(-s * P[rng, j] for j, s in legs.values())

    # minute-level path with optional rolls at daily close
    exit_i, reason = iexit, 'time'
    rolls = []
    cur = i0
    basis = credit  # net credit of currently open structure (for pt/sl reference keep original credit)
    daily_mtm = []
    checkpoints = [cyc.day_close_idx[d] for d in cyc.days if d in cyc.day_close_idx and cyc.day_close_idx[d] > i0 and cyc.day_close_idx[d] <= iexit]
    if not checkpoints or checkpoints[-1] != iexit:
        checkpoints.append(iexit)
    seg_start = i0 + 1
    done = False
    open_credit = credit  # credit of currently open legs at their entry prices
    for cp in checkpoints:
        rng = np.arange(seg_start, cp + 1)
        if len(rng):
            val = pos_val(rng)  # cost to close
            pnl = realized + open_credit - val
            hit = np.zeros(len(rng), bool)
            if v.pt is not None:
                hit |= pnl >= v.pt * credit
            if v.sl is not None:
                hit |= pnl <= -v.sl * credit
            if hit.any():
                k = np.argmax(hit)
                exit_i = rng[k]
                reason = 'pt' if (v.pt is not None and pnl[k] >= v.pt * credit) else 'sl'
                done = True
                break
            daily_mtm.append((cyc.dates[cp], float(pnl[-1])))
        seg_start = cp + 1
        if cp == iexit:
            break
        # daily roll check
        if v.roll and len(rolls) < v.max_rolls:
            dp = abs(cyc.D[cp, legs['pe'][0]])
            dc = abs(cyc.D[cp, legs['ce'][0]])
            if not (np.isnan(dp) or np.isnan(dc)):
                tested, untested = (('pe', 'ce') if dp > dc else ('ce', 'pe'))
                if max(dp, dc) >= v.roll_trigger:
                    tgt = v.delta
                    nj = cyc.pick(cp, 'CE' if untested == 'ce' else 'PE', tgt)
                    if nj is not None and nj != legs[untested][0]:
                        ks = cyc.strike(nj)
                        # never invert past the tested strike
                        ts_ = cyc.strike(legs[tested][0])
                        ok = (untested == 'ce' and ks > ts_) or (untested == 'pe' and ks < ts_)
                        if ok:
                            oj = legs[untested][0]
                            oldpx, newpx = P[cp, oj], P[cp, nj]
                            # close old short, open new short
                            realized += (entry_px[untested] - oldpx)
                            open_credit -= entry_px[untested]
                            cost += slip(oldpx) + charges_points(oldpx, 'buy', cyc.dates[cp])
                            cost += slip(newpx) + charges_points(newpx, 'sell', cyc.dates[cp])
                            legs[untested][0] = nj
                            entry_px[untested] = newpx
                            open_credit += newpx
                            rolls.append({'date': str(cyc.dates[cp].date()), 'side': untested, 'from': cyc.strike(oj), 'to': ks})
    # exit
    exit_val = 0.0
    for k, (j, s) in legs.items():
        px = P[exit_i, j]
        exit_val += -s * px
        cost += slip(px) + charges_points(px, 'buy' if s < 0 else 'sell', cyc.dates[exit_i])
    gross = realized + open_credit - exit_val
    net = gross - cost
    if done:
        daily_mtm.append((cyc.dates[exit_i], float(gross)))
    # apply costs to mtm proportionally: entry costs immediately, exit costs at the end
    mtm = []
    for k, (d, p) in enumerate(daily_mtm):
        mtm.append((str(d.date()), round(p - (cost if k == len(daily_mtm) - 1 else cost * 0.5), 2)))
    spot0, spot1 = cyc.spot[i0], cyc.spot[exit_i]
    path = cyc.spot[i0:exit_i + 1]
    width = None
    if v.wing_delta:
        width = max(cyc.strike(legs['pe'][0]) - cyc.strike(legs['lpe'][0]), cyc.strike(legs['lce'][0]) - cyc.strike(legs['ce'][0]))
    return {
        'expiry': str(cyc.expiry.date()), 'entry': str(date0.date()), 'exit': str(cyc.dates[exit_i].date()),
        'entry_dte': cyc.day_dte[date0], 'exit_dte': cyc.day_dte[cyc.dates[exit_i]],
        'days': int((cyc.dates[exit_i] - date0).days),
        'pe': cyc.strike(pe), 'ce': cyc.strike(ce), 'spot0': round(float(spot0), 1), 'spot1': round(float(spot1), 1),
        'move_pct': round(float(spot1 / spot0 - 1) * 100, 2),
        'max_up': round(float(path.max() / spot0 - 1) * 100, 2), 'max_dn': round(float(path.min() / spot0 - 1) * 100, 2),
        'credit': round(float(credit), 2), 'gross': round(float(gross), 2), 'cost': round(float(cost), 2),
        'pnl': round(float(net), 2), 'reason': reason, 'rolls': rolls, 'width': width, 'mtm': mtm,
        'pe_px': round(float(entry_px.get('pe', 0)), 2),
    }
