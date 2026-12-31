45→21 DTE ATM straddle backtest (NIFTY / BANKNIFTY monthly options, 1-minute data)
==============================================================================

Builds on the 45-21 strangle code (../45-21-strangle-backtest-code). That project's
extract.py + run.py create the per-expiry cache folders byexp_NIFTY / byexp_BANKNIFTY
that these scripts read. The scripts expect this layout:

  bt/        engine.py, byexp_NIFTY/, byexp_BANKNIFTY/, stats_NIFTY.json, stats_BANKNIFTY.json (strangle results)
  chartjs/   chart.umd.min.js  (Chart.js 4.4.1, from cdnjs; it gets embedded into the page)
  straddle/  the files in this folder

Run order (from the straddle folder):
  python srun45.py NIFTY          -> sresults45_NIFTY.json   (~5 min, all 56 variations)
  python srun45.py BANKNIFTY      -> sresults45_BANKNIFTY.json
  python sstats.py NIFTY 45       -> sstats45_NIFTY.json (prints a table of all variations)
  python sstats.py BANKNIFTY 45
  python build_sdata45.py         -> sdata45.js (data embedded into the page)
  python sbuild_page45.py <out.html>   (template + CSS + Chart.js + data + verdict -> single offline HTML)
  python sbuild_xlsx45.py <out.xlsx> (every 45→21 trade, both indices; open once in Excel to calculate)

Files
  sengine.py      straddle engine: synthetic-ATM strike, series-start entry, per-leg stops,
                  combined stops/targets, re-centring, iron-fly wings, long straddles,
                  intrinsic-value floor for stale deep-ITM prices
  engine.py       copy of the strangle engine (Cycle loader, slippage, Indian charges)
  srun45.py       list of variations (base = entry 45 DTE, exit 21 DTE) (add new ones with add(...)) and the main loop
  sstats.py       metrics; keeps every variation on the same set of cycles as the 45→21 base
  verdict45.js    the six "What the data says" cards (numbers are filled in from the data)
  stemplate45.html the page; css.txt is the shared stylesheet

Key assumptions: entry 10:00, exit 15:15, slippage 0.5 pt + 0.5% per leg each way,
STT/exchange/SEBI/GST/stamp/brokerage by date, margin = 12% of notional (wing width for
iron flies; long straddles use the same 12% so their % returns match their ₹ P&L). Option prices are floored at intrinsic value
because deep in-the-money strikes often stop trading (e.g. 26 Mar 2020 expiry).
