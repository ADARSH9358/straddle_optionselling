
import json
import sys
import datetime as dt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.utils import get_column_letter as L
from openpyxl.comments import Comment


# ============================================================
# COMMAND-LINE ARGUMENTS
# ============================================================

if len(sys.argv) < 2:
    raise SystemExit(
        "Usage:\n"
        "  python script.py output.xlsx\n"
        "  python script.py output.xlsx BANKNIFTY"
    )

OUT = sys.argv[1]

INCLUDE_BANKNIFTY = (
    len(sys.argv) > 2
    and sys.argv[2].upper() == 'BANKNIFTY'
)

UNDERLYINGS = [('NIFTY', 'Summary!$B$5')]

if INCLUDE_BANKNIFTY:
    UNDERLYINGS.append(('BANKNIFTY', 'Summary!$B$6'))


# ============================================================
# FORMATTING
# ============================================================

F = 'Arial'

f_base = Font(name=F, size=10)
f_bold = Font(name=F, size=10, bold=True)
f_head = Font(name=F, size=10, bold=True, color='FFFFFF')
f_title = Font(name=F, size=16, bold=True)
f_sub = Font(name=F, size=10, italic=True, color='666666')
f_input = Font(name=F, size=11, bold=True, color='0000FF')

fill_head = PatternFill('solid', fgColor='1F2937')
fill_group = PatternFill('solid', fgColor='374151')
fill_input = PatternFill('solid', fgColor='FFFF00')
fill_sec = PatternFill('solid', fgColor='E5E7EB')

thin = Side(style='thin', color='D1D5DB')
box = Border(left=thin, right=thin, top=thin, bottom=thin)

center = Alignment(
    horizontal='center',
    vertical='center',
    wrap_text=True
)

green_fill = PatternFill('solid', fgColor='DCFCE7')
red_fill = PatternFill('solid', fgColor='FEE2E2')


PTS = '#,##0.00;[Red]-#,##0.00;-'
RS = '"₹"#,##0;[Red]-"₹"#,##0;-'
PCT = '0.00%;[Red]-0.00%;-'
PCT1 = '0.0%'
DATE = 'dd-mmm-yyyy'
DTM = 'dd-mmm-yyyy hh:mm'
INT = '#,##0'


# ============================================================
# LOT SIZE AND MARGIN
# ============================================================

LOT = {
    'NIFTY': 65,
    'BANKNIFTY': 30
}

MARGIN = 0.12


# ============================================================
# WORKBOOK
# ============================================================

wb = Workbook()

# ---------------- Summary ----------------

S = wb.active
S.title = 'Summary'
S.sheet_view.showGridLines = False

S['A1'] = '16-Delta Short Strangle · Sell at 45 DTE, Exit at 21 DTE'
S['A1'].font = f_title

S['A2'] = (
    'Every monthly cycle: NIFTY Jan 2020 – Oct 2026 expiries, '
    'real 1-minute option prices, after slippage and Indian charges.'
)

if INCLUDE_BANKNIFTY:
    S['A2'] = (
        'Every monthly cycle: NIFTY Jan 2020 – Oct 2026 and '
        'BANKNIFTY Jan 2020 – Sep 2026 expiries, '
        'real 1-minute option prices, after slippage and Indian charges.'
    )

S['A2'].font = f_sub
S['A2'].alignment = Alignment(wrap_text=True, vertical='top')
S.merge_cells('A2:H2')
S.row_dimensions[2].height = 28

S['A4'] = 'Lot quantity (edit the yellow cells, all ₹ figures update)'
S['A4'].font = f_bold

S['A5'] = 'NIFTY qty'
S['B5'] = LOT['NIFTY']

for c in ('A5', 'B5'):
    S[c].font = f_base

S['B5'].font = f_input
S['B5'].fill = fill_input
S['B5'].border = box
S['B5'].alignment = center

S['C5'] = (
    'Current NSE lot size. Applied to every trade, '
    'including years when the official lot size was different.'
)
S['C5'].font = f_sub

if INCLUDE_BANKNIFTY:
    S['A6'] = 'BANKNIFTY qty'
    S['B6'] = LOT['BANKNIFTY']

    for c in ('A6', 'B6'):
        S[c].font = f_base

    S['B6'].font = f_input
    S['B6'].fill = fill_input
    S['B6'].border = box
    S['B6'].alignment = center

    S['C6'] = S['C5'].value
    S['C6'].font = f_sub

S['A7'] = 'Margin estimate'
S['B7'] = MARGIN
S['B7'].number_format = '0%'

S['B7'].font = f_input
S['B7'].fill = fill_input
S['B7'].border = box
S['B7'].alignment = center

S['A7'].font = f_base

S['C7'] = (
    'Approximate SPAN + exposure margin for a naked strangle, '
    'as % of notional (spot × qty). Your broker\'s real margin will differ.'
)
S['C7'].font = f_sub


# ============================================================
# TRADE SHEET COLUMNS
# ============================================================

COLS = [
    ('#', None, 5, INT, ''),
    ('Expiry', 'expiry', 12, DATE, 'Cycle'),
    ('Entry (date & time)', 'entry_ts', 17, DTM, 'Cycle'),
    ('Exit (date & time)', 'exit_ts', 17, DTM, 'Cycle'),
    ('Days held', 'days', 7, INT, 'Cycle'),
    ('DTE at entry', 'entry_dte', 7, INT, 'Cycle'),
    ('DTE at exit', 'exit_dte', 7, INT, 'Cycle'),
    ('Spot at entry', 'spot0', 10, '#,##0.0', 'Underlying'),
    ('Spot at exit', 'spot1', 10, '#,##0.0', 'Underlying'),
    ('Spot move', 'move_pct', 9, PCT, 'Underlying'),
    ('Max up during trade', 'max_up', 9, PCT, 'Underlying'),
    ('Max down during trade', 'max_dn', 9, PCT, 'Underlying'),
    ('IV rank at entry', 'ivr', 8, '0', 'Underlying'),
    ('PE strike', 'pe', 9, INT, 'Put leg (sold)'),
    ('PE delta at entry', 'pe_d', 8, '0.00', 'Put leg (sold)'),
    ('PE sell price', 'pe_in', 9, PTS, 'Put leg (sold)'),
    ('PE buy-back price', 'pe_out', 9, PTS, 'Put leg (sold)'),
    ('CE strike', 'ce', 9, INT, 'Call leg (sold)'),
    ('CE delta at entry', 'ce_d', 8, '0.00', 'Call leg (sold)'),
    ('CE sell price', 'ce_in', 9, PTS, 'Call leg (sold)'),
    ('CE buy-back price', 'ce_out', 9, PTS, 'Call leg (sold)'),
    ('Credit received (pts)', None, 10, PTS, 'P&L in points'),
    ('Cost to close (pts)', None, 10, PTS, 'P&L in points'),
    ('Gross P&L (pts)', None, 10, PTS, 'P&L in points'),
    ('Slippage + charges (pts)', 'cost', 10, PTS, 'P&L in points'),
    ('Net P&L (pts)', None, 10, PTS, 'P&L in points'),
    ('Net P&L (₹ per lot)', None, 12, RS, 'P&L in ₹'),
    ('Cumulative P&L (₹)', None, 13, RS, 'P&L in ₹'),
    ('Drawdown from peak (₹)', None, 13, RS, 'P&L in ₹'),
    ('Approx margin (₹)', None, 12, RS, 'P&L in ₹'),
    ('Return on margin', None, 9, PCT, 'P&L in ₹'),
    ('Result', None, 7, '@', 'P&L in ₹'),
    ('Year', None, 7, '0', 'P&L in ₹'),
]

C = {
    h: L(i + 1)
    for i, (h, *_) in enumerate(COLS)
}

HDR = 3
FIRST = HDR + 1


# ============================================================
# DATE CONVERSION
# ============================================================

def to_date(s):
    return dt.datetime.strptime(s, '%Y-%m-%d').date()


def to_dt(s):
    return dt.datetime.strptime(s, '%Y-%m-%d %H:%M')


# ============================================================
# LOAD TRADE DATA AND CREATE SHEETS
# ============================================================

sheets = {}

for U, qcell in UNDERLYINGS:

    json_file = f'base_legs_{U}.json'

    print(f'Loading {json_file}...')

    with open(json_file) as file:
        T = json.load(file)

    ws = wb.create_sheet(f'{U} Trades')
    ws.sheet_view.showGridLines = False

    ws['A1'] = (
        f'{U} · 16Δ short strangle, '
        f'45 → 21 DTE · every trade ({len(T)} cycles)'
    )

    ws['A1'].font = Font(name=F, size=13, bold=True)

    # Group headers

    groups = []

    for i, (h, k, w, fmt, g) in enumerate(COLS):

        if i == 0 or g != COLS[i - 1][4]:
            groups.append([g, i + 1, i + 1])
        else:
            groups[-1][2] = i + 1

    for g, a, b in groups:

        c = ws.cell(row=2, column=a, value=g)
        c.font = f_head
        c.fill = fill_group
        c.alignment = center

        if b > a:
            ws.merge_cells(
                start_row=2,
                start_column=a,
                end_row=2,
                end_column=b
            )

        for j in range(a, b + 1):
            ws.cell(row=2, column=j).fill = fill_group

    # Column headers

    for i, (h, k, w, fmt, g) in enumerate(COLS):

        c = ws.cell(row=HDR, column=i + 1, value=h)

        c.font = f_head
        c.fill = fill_head
        c.alignment = center
        c.border = box

        ws.column_dimensions[L(i + 1)].width = w

    ws.row_dimensions[HDR].height = 42

    n = len(T)
    LAST = FIRST + n - 1

    # Trade rows

    for r_i, t in enumerate(T):

        r = FIRST + r_i
        vals = {}

        for h, k, w, fmt, g in COLS:

            if k is None:
                continue

            v = t[k]

            if k == 'expiry':
                v = to_date(v)

            elif k in ('entry_ts', 'exit_ts'):
                v = to_dt(v)

            elif k in ('move_pct', 'max_up', 'max_dn'):
                v = v / 100

            elif k == 'ivr':
                v = None if v is None or v != v else v

            vals[h] = v

        # Excel formulas

        f = {
            '#': r_i + 1,

            'Credit received (pts)':
                f"={C['PE sell price']}{r}+{C['CE sell price']}{r}",

            'Cost to close (pts)':
                f"={C['PE buy-back price']}{r}+{C['CE buy-back price']}{r}",

            'Gross P&L (pts)':
                f"={C['Credit received (pts)']}{r}-{C['Cost to close (pts)']}{r}",

            'Net P&L (pts)':
                f"={C['Gross P&L (pts)']}{r}-{C['Slippage + charges (pts)']}{r}",

            'Net P&L (₹ per lot)':
                f"={C['Net P&L (pts)']}{r}*{qcell}",

            'Cumulative P&L (₹)':
                f"=SUM(${C['Net P&L (₹ per lot)']}${FIRST}:{C['Net P&L (₹ per lot)']}{r})",

            'Drawdown from peak (₹)':
                f"={C['Cumulative P&L (₹)']}{r}-MAX(0,MAX(${C['Cumulative P&L (₹)']}${FIRST}:{C['Cumulative P&L (₹)']}{r}))",

            'Approx margin (₹)':
                f"={C['Spot at entry']}{r}*{qcell}*Summary!$B$7",

            'Return on margin':
                f"={C['Net P&L (₹ per lot)']}{r}/{C['Approx margin (₹)']}{r}",

            'Result':
                f"=IF({C['Net P&L (pts)']}{r}>0,\"Win\",\"Loss\")",

            'Year':
                f"=YEAR({C['Exit (date & time)']}{r})"
        }

        vals.update(f)

        for i, (h, k, w, fmt, g) in enumerate(COLS):

            c = ws.cell(
                row=r,
                column=i + 1,
                value=vals[h]
            )

            c.font = f_base
            c.number_format = fmt
            c.border = box

            if h in (
                '#', 'Result', 'Year',
                'Days held', 'DTE at entry',
                'DTE at exit', 'IV rank at entry'
            ):
                c.alignment = Alignment(horizontal='center')

        ws.cell(row=r, column=1).font = Font(
            name=F,
            size=10,
            color='6B7280'
        )

    # Total row

    tr = LAST + 2

    ws.cell(row=tr, column=1, value='Total').font = f_bold

    for h in (
        'Credit received (pts)',
        'Gross P&L (pts)',
        'Slippage + charges (pts)',
        'Net P&L (pts)',
        'Net P&L (₹ per lot)'
    ):

        c = ws[f"{C[h]}{tr}"]

        c.value = f"=SUM({C[h]}{FIRST}:{C[h]}{LAST})"

        c.font = f_bold
        c.number_format = next(x[3] for x in COLS if x[0] == h)
        c.fill = fill_sec
        c.border = box

    for j in range(1, len(COLS) + 1):
        ws.cell(row=tr, column=j).fill = fill_sec

    ws.cell(
        row=tr + 2,
        column=1,
        value=(
            'Credit, cost to close, gross/net P&L, ₹, cumulative, '
            'drawdown, margin, return, result and year columns are '
            'live formulas; every other column is backtest data. '
            'Change lot qty or margin % on the Summary sheet.'
        )
    ).font = f_sub

    # Conditional formatting

    rng = (
        f"{C['Net P&L (pts)']}{FIRST}:"
        f"{C['Net P&L (₹ per lot)']}{LAST}"
    )

    ws.conditional_formatting.add(
        rng,
        CellIsRule(
            operator='greaterThan',
            formula=['0'],
            fill=green_fill
        )
    )

    ws.conditional_formatting.add(
        rng,
        CellIsRule(
            operator='lessThanOrEqual',
            formula=['0'],
            fill=red_fill
        )
    )

    res = f"{C['Result']}{FIRST}:{C['Result']}{LAST}"

    ws.conditional_formatting.add(
        res,
        FormulaRule(
            formula=[f'{C["Result"]}{FIRST}="Win"'],
            font=Font(name=F, color='15803D', bold=True)
        )
    )

    ws.conditional_formatting.add(
        res,
        FormulaRule(
            formula=[f'{C["Result"]}{FIRST}="Loss"'],
            font=Font(name=F, color='B91C1C', bold=True)
        )
    )

    ws.freeze_panes = ws.cell(row=FIRST, column=3)
    ws.auto_filter.ref = f"A{HDR}:{L(len(COLS))}{LAST}"

    # Header comments

    notes = {
        'Entry (date & time)':
            'First 1-minute bar at or after 10:00 on the trading day closest to 45 calendar days before expiry.',

        'Exit (date & time)':
            '15:15 on the first trading day with 21 or fewer calendar days to expiry.',

        'IV rank at entry':
            'ATM implied volatility vs. its trailing 252-day range (0 = lowest, 100 = highest). Blank where less than 60 days of IV history existed.',

        'PE sell price':
            'Put option price at the entry bar (3-bar median of 1-minute closes, removes one-tick spikes). Slippage is charged separately.',

        'PE buy-back price':
            'Put option price at the exit bar (same 3-bar median).',

        'CE sell price':
            'Call option price at the entry bar (3-bar median of 1-minute closes).',

        'CE buy-back price':
            'Call option price at the exit bar (same 3-bar median).',

        'Slippage + charges (pts)':
            'Per leg, per side: slippage 0.5 pt + 0.5% of price, plus STT (rate in force on that date), NSE exchange charges, SEBI fee, GST, stamp duty and ₹20 brokerage per order, all converted to points.',

        'Drawdown from peak (₹)':
            'Closed-trade drawdown: cumulative P&L minus its highest value so far. The open-position (mark-to-market) drawdown during a trade can be deeper.',

        'Approx margin (₹)':
            'Spot at entry × lot qty × margin % (Summary sheet). An estimate, not real SPAN margin.',

        'Max up during trade':
            'Highest spot level reached between entry and exit, vs. entry spot.',

        'Max down during trade':
            'Lowest spot level reached between entry and exit, vs. entry spot.'
    }

    for h, txt in notes.items():

        cm = Comment(txt, 'Backtest')
        cm.width = 300
        cm.height = 110

        ws[f"{C[h]}{HDR}"].comment = cm

    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f'{HDR}:{HDR}'

    sheets[U] = (ws.title, FIRST, LAST)


# ============================================================
# SUMMARY METRICS
# ============================================================

def rng(U, h):

    t, a, b = sheets[U]

    return (
        f"'{t}'!${C[h]}${a}:${C[h]}${b}"
    )


r0 = 9

S.cell(
    row=r0,
    column=1,
    value='Results (base variant, all trades)'
).font = f_bold

# Dynamic headers

hdr = ['Metric'] + [U for U, _ in UNDERLYINGS]

for j, h in enumerate(hdr):

    c = S.cell(row=r0 + 1, column=j + 1, value=h)

    c.font = f_head
    c.fill = fill_head
    c.alignment = center
    c.border = box


M = [
    ('Trades', lambda U: f"=COUNT({rng(U,'Net P&L (pts)')})", INT),

    ('Winning trades', lambda U: f"=COUNTIF({rng(U,'Net P&L (pts)')},\">0\")", INT),

    ('Losing trades', lambda U: f"=COUNTIF({rng(U,'Net P&L (pts)')},\"<=0\")", INT),

    ('Win rate', lambda U: f"=COUNTIF({rng(U,'Net P&L (pts)')},\">0\")/COUNT({rng(U,'Net P&L (pts)')})", PCT1),

    ('Total net P&L (pts)', lambda U: f"=SUM({rng(U,'Net P&L (pts)')})", PTS),

    ('Total net P&L (₹ per lot)', lambda U: f"=SUM({rng(U,'Net P&L (₹ per lot)')})", RS),

    ('Average P&L per trade (₹)', lambda U: f"=AVERAGE({rng(U,'Net P&L (₹ per lot)')})", RS),

    ('Average winner (₹)', lambda U: f"=AVERAGEIF({rng(U,'Net P&L (₹ per lot)')},\">0\")", RS),

    ('Average loser (₹)', lambda U: f"=AVERAGEIF({rng(U,'Net P&L (₹ per lot)')},\"<=0\")", RS),

    ('Best trade (₹)', lambda U: f"=MAX({rng(U,'Net P&L (₹ per lot)')})", RS),

    ('Worst trade (₹)', lambda U: f"=MIN({rng(U,'Net P&L (₹ per lot)')})", RS),

    ('Profit factor (gross wins ÷ gross losses)', lambda U: f"=SUMIF({rng(U,'Net P&L (pts)')},\">0\")/-SUMIF({rng(U,'Net P&L (pts)')},\"<=0\")", '0.00'),

    ('Max closed-trade drawdown (₹)', lambda U: f"=MIN({rng(U,'Drawdown from peak (₹)')})", RS),

    ('Average credit collected (pts)', lambda U: f"=AVERAGE({rng(U,'Credit received (pts)')})", PTS),

    ('Total slippage + charges (₹)', lambda U: f"=SUM({rng(U,'Slippage + charges (pts)')})*{'Summary!$B$5' if U=='NIFTY' else 'Summary!$B$6'}", RS),

    ('Average days in trade', lambda U: f"=AVERAGE({rng(U,'Days held')})", '0.0'),

    ('Average return on margin per trade', lambda U: f"=AVERAGE({rng(U,'Return on margin')})", PCT),
]

for i, (name, fn, fmt) in enumerate(M):

    r = r0 + 2 + i

    a = S.cell(row=r, column=1, value=name)
    a.font = f_base
    a.border = box

    for j, (U, _) in enumerate(UNDERLYINGS):

        c = S.cell(
            row=r,
            column=2 + j,
            value=fn(U)
        )

        c.font = f_base
        c.number_format = fmt
        c.border = box
        c.alignment = Alignment(horizontal='right')

mend = r0 + 2 + len(M)


# ============================================================
# YEARLY SUMMARY - DYNAMIC COLUMNS
# ============================================================

y0 = mend + 1

S.cell(
    row=y0,
    column=1,
    value='Net P&L by year of exit (₹ per lot)'
).font = f_bold

year_headers = ['Year']

for U, _ in UNDERLYINGS:
    year_headers.extend([U, f'{U} trades'])

for j, h in enumerate(year_headers):

    c = S.cell(row=y0 + 1, column=j + 1, value=h)

    c.font = f_head
    c.fill = fill_head
    c.alignment = center
    c.border = box


years = list(range(2020, 2027))

for i, y in enumerate(years):

    r = y0 + 2 + i

    c = S.cell(row=r, column=1, value=y)

    c.font = f_base
    c.border = box
    c.alignment = Alignment(horizontal='center')
    c.number_format = '0'

    for j, (U, _) in enumerate(UNDERLYINGS):

        col = 2 + j * 2

        c1 = S.cell(
            row=r,
            column=col,
            value=(
                f"=SUMIFS("
                f"{rng(U,'Net P&L (₹ per lot)')},"
                f"{rng(U,'Year')},$A{r})"
            )
        )

        c2 = S.cell(
            row=r,
            column=col + 1,
            value=(
                f"=COUNTIFS("
                f"{rng(U,'Year')},$A{r})"
            )
        )

        c1.font = f_base
        c1.number_format = RS
        c1.border = box

        c2.font = f_base
        c2.number_format = INT
        c2.border = box


yt = y0 + 2 + len(years)

S.cell(row=yt, column=1, value='Total').font = f_bold
S.cell(row=yt, column=1).fill = fill_sec
S.cell(row=yt, column=1).border = box

for j, (U, _) in enumerate(UNDERLYINGS):

    col = 2 + j * 2

    for offset in range(2):

        c = S.cell(row=yt, column=col + offset)

        letter = L(col + offset)

        c.value = f"=SUM({letter}{y0+2}:{letter}{yt-1})"

        c.font = f_bold
        c.number_format = RS if offset == 0 else INT
        c.border = box
        c.fill = fill_sec


# ============================================================
# YEARLY TOTAL CHECK
# ============================================================

S.cell(
    row=yt + 1,
    column=1,
    value='Check vs. total above'
).font = f_sub

# Total net P&L per lot metric row
total_metric_row = r0 + 2 + 5

for j, (U, _) in enumerate(UNDERLYINGS):

    yearly_col = L(2 + j * 2)
    metric_col = L(2 + j)

    c = S.cell(
        row=yt + 1,
        column=2 + j * 2,
        value=(
            f'=IF(ABS({yearly_col}{yt}-'
            f'{metric_col}{total_metric_row})<1,'
            '"OK","MISMATCH")'
        )
    )

    c.font = f_bold
    c.alignment = Alignment(horizontal='center')


# ============================================================
# STRATEGY RULES
# ============================================================

n0 = yt + 3

S.cell(
    row=n0,
    column=1,
    value='Strategy rules'
).font = f_bold


rules = [
    'Underlying: index monthly expiries (the last expiry of each calendar month).',

    'Entry: 10:00 on the trading day closest to 45 calendar days before expiry.',

    'Sell 1 put and 1 call, each the strike whose delta is closest to 0.16 (strikes in multiples of 100).',

    'Exit: buy both legs back at 15:15 on the first trading day with 21 or fewer days to expiry. No profit target, no stop loss, no adjustments.',

    'One position at a time, one lot. Every cycle is taken; there is no filter.',

    'Costs: slippage of 0.5 pt + 0.5% of price on every leg, entry and exit, plus STT at the rate in force on the trade date (0.05% → 0.0625% from Apr 2023 → 0.1% from Oct 2024 → 0.15% from Apr 2026, on the sell side), exchange charges, SEBI fee, GST, stamp duty and ₹20 brokerage per order.',

    'Past results do not guarantee future returns. A short strangle has unlimited risk; open-position losses during crashes can be much larger than the closed-trade drawdown shown here. Educational use only, not investment advice.'
]

if INCLUDE_BANKNIFTY:

    rules.insert(
        6,
        'Missing cycles (no data for that monthly expiry, so no trade): NIFTY Nov 2021, Dec 2021, Jun 2023. BANKNIFTY Apr–Jun 2020; Jan, Mar, May, Nov 2021; Mar–Apr 2024.'
    )

else:

    rules.insert(
        6,
        'Missing NIFTY cycles (no data for that monthly expiry, so no trade): November 2021, December 2021 and June 2023.'
    )


for i, t in enumerate(rules):

    c = S.cell(
        row=n0 + 1 + i,
        column=1,
        value=f'{i+1}. {t}'
    )

    c.font = f_base
    c.alignment = Alignment(
        wrap_text=True,
        vertical='top'
    )

    S.merge_cells(
        start_row=n0 + 1 + i,
        start_column=1,
        end_row=n0 + 1 + i,
        end_column=8
    )

    S.row_dimensions[n0 + 1 + i].height = (
        15 * (1 + len(t) // 165)
    )


# ============================================================
# FINAL FORMATTING
# ============================================================

S.column_dimensions['A'].width = 40

for col in 'BCDE':
    S.column_dimensions[col].width = 16

for col in 'FGH':
    S.column_dimensions[col].width = 12

S.page_setup.orientation = 'landscape'
S.page_setup.fitToWidth = 1
S.page_setup.fitToHeight = 0
S.sheet_properties.pageSetUpPr.fitToPage = True


# ============================================================
# SAVE WORKBOOK
# ============================================================

wb.save(OUT)

print()
print('======================================')
print('Excel report generated successfully')
print('======================================')
print('Output:', OUT)
print('Included underlyings:', ', '.join(U for U, _ in UNDERLYINGS))
print('======================================')
