"""Follow the leaders: the strategy from https://finzdata.com/alpha-factory, three ways.
1. Alpha Factory's 7 automatic checks   2. Alpha Factory's server backtest   3. An event-driven re-run in NautilusTrader

pip install "git+https://github.com/FinzData-com/nautilus-FinzData-Alpha-Factory"
export FINZDATA_API_KEY=...   # free key, email only: https://finzdata.com/account?ref=github-nautilus-alpha-factory
"""
from nautilus_alpha_factory import AlphaFactory, run_in_nautilus

spec = {
    "universe": ["SPY", "QQQ", "IWM", "TLT", "GLD"],     # US large caps, tech, small caps, long Treasuries, gold
    "start": "2023-01-01", "end": "2026-11-30",
    "signal": {"type": "momentum", "lookback": 126, "skip": 0},
    "rebalance": "M", "top_n": 2, "costs_bps": 0, "side": "long",
}

af = AlphaFactory()
verdict = af.check(spec=spec)
print(f"Alpha Factory checks: {verdict['passed']} of {verdict['of']} passed, verdict: {verdict['verdict']}")
for c in verdict["checks"]:
    print(("  PASS " if c["pass"] else "  FAIL ") + c["plain"])

server = af.backtest(spec)["stats"]
local = run_in_nautilus(spec)["stats"]
print(f"\n{'':22}{'Alpha Factory':>15}{'NautilusTrader':>16}")
for k, label in (("cagr", "Growth per year"), ("vol", "Volatility"), ("sharpe", "Sharpe"), ("max_drawdown", "Worst drop")):
    fmt = "{:>15.2f}" if k == "sharpe" else "{:>15.1%}"
    print(f"{label:22}" + fmt.format(server[k]) + " " + fmt.format(local[k]))
