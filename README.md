<p align="center"><a href="https://finzdata.com/alpha-factory?ref=github-nautilus-alpha-factory"><img src="https://finzdata.com/assets/brand/finzdata-logo-tagline-square-dark.png" alt="FinzData: Clean Data. Real Insights. Real Alpha." width="300"></a></p>

# nautilus-FinzData Alpha Factory

**Alpha Factory by FinzData, inside NautilusTrader.** Pull any published FinzData Hub strategy, test it on Alpha Factory's servers with seven automatic overfitting checks, and re-run it event-driven in NautilusTrader on point-in-time, survivorship-free FinzData bars. Free, not freemium: browsing strategies, the seven checks and five server backtests a day come with a free key.

> **Our commitment is simple: the best breadth and depth of data in the industry, at the best value.** We spend hundreds of engineering hours so that you have the best data in the industry, and we are your partner in this journey. Support: info@finzdata.com

## Why

People trade to make money, and a backtest decides where that money goes. Most backtests lie: they test on today's survivors, use numbers that were revised later, and report the one lucky setting out of hundreds tried. Alpha Factory checks every idea for those failures before you trust it, and NautilusTrader lets you re-run the same idea event by event, with real order handling, before it ever touches capital.

- **Seven automatic checks**: costs doubled, settings moved 20% either way, survivorship, two halves, beat the benchmark, enough evidence, and deflated Sharpe after every trial you ran. One verdict: holds up, fragile, or not enough evidence.
- **Same data, both engines**: Alpha Factory and NautilusTrader read the same point-in-time FinzData history, delisted stocks included, so differences come from the engine, not the data.
- **Built for AI agents and quants**: the same Alpha Factory is an MCP server for Claude, ChatGPT and Cursor.

## Quick start

```bash
pip install "git+https://github.com/FinzData-com/nautilus-FinzData-Alpha-Factory"
export FINZDATA_API_KEY=your_key   # free key, email only: https://finzdata.com/account?ref=github-nautilus-alpha-factory
```

```python
from nautilus_alpha_factory import AlphaFactory, run_in_nautilus

spec = {"universe": ["SPY", "QQQ", "IWM", "TLT", "GLD"], "start": "2023-01-01", "end": "2026-11-30",
        "signal": {"type": "momentum", "lookback": 126, "skip": 0}, "rebalance": "M", "top_n": 2,
        "costs_bps": 0, "side": "long"}

af = AlphaFactory()
print(af.check(spec=spec)["verdict"])     # Alpha Factory's seven checks
server = af.backtest(spec)                 # the spec on Alpha Factory's servers
local = run_in_nautilus(spec)              # fills a ParquetDataCatalog and re-runs it in a NautilusTrader BacktestEngine
```

Every Hub strategy works the same way: `spec = af.strategy("<slug>")["spec"]`. Browse them with `af.strategies()` or at https://data.finzdata.com/strategies.

## Measured: Alpha Factory and NautilusTrader on the same idea

"Follow the leaders" from https://finzdata.com/alpha-factory: each month hold the two strongest of SPY, QQQ, IWM, TLT and GLD by six-month return. January 2023 to November 2026, no trading costs in either engine. Run with `examples/follow_the_leaders.py` on 2026-12-13 (NautilusTrader 1.231, nautilus-finzdata 0.1.6).

| | Alpha Factory | NautilusTrader |
| --- | --- | --- |
| Growth per year | 17.3% | 16.8% |
| Volatility | 16.3% | 14.5% |
| Sharpe | 1.06 | 1.14 |
| Worst drop | -16.5% | -13.9% |

The engines agree closely. The small gap comes from execution: NautilusTrader fills each monthly market order on the next price, in whole shares, with 2% of equity held back as cash. Alpha Factory's checks passed 5 of 7 and returned "not enough evidence": under four years and about 92 trades fall short of the 1,260-day evidence bar, and the deflated Sharpe accounts for every setting tried. Extend `start` to 2007 and run the checks again.

Hypothetical backtests on point-in-time prices. Past results do not predict future results. Analysis, not investment advice.

## What is in the package

| Call | What it does |
| --- | --- |
| `AlphaFactory().strategies(limit=20)` | Published FinzData Hub strategies with their out-of-sample records |
| `AlphaFactory().strategy(slug)` | One strategy's full spec, backtest and forward record |
| `AlphaFactory().check(spec=... \| slug=... \| run_id=...)` | The seven checks and the verdict |
| `AlphaFactory().backtest(spec)` | A server backtest: stats, benchmark and equity curve |
| `fill_catalog(spec, "catalog")` | Writes the spec's instruments and daily bars, with look-back warm-up, into a NautilusTrader `ParquetDataCatalog` |
| `momentum_strategy(spec)` | A NautilusTrader `Strategy` that executes an Alpha Factory monthly momentum spec |
| `run_in_nautilus(spec)` | Catalog, engine, strategy and stats in one call |

Stocks and ETFs are written as tickers (`"SPY"`), futures with a leading slash (`"/ES"`). This release re-runs monthly long-only momentum specs in NautilusTrader; every other family runs on Alpha Factory's servers with `backtest()`.

## Data and pricing

FinzData covers 16,000+ US stocks since January 2000, delisted included, 5,100+ ETFs, 139 futures markets with every contract since 2007, options chains, dealer gamma (GEX), tick trades, FX, crypto, indexes, 22,700+ macro series with every vintage, corporate actions, a security master, buybacks and Research Master.

- Free key, email only: the last 12 months of daily data and five Alpha Factory backtests a day.
- Complete bundles, one-time and yours to keep: Futures, GEX, FX, Indexes or Crypto Complete, **$79** each.
- S&P 500 Special and Nasdaq-100 Special: **$195** each for $521 of futures, index, options, GEX, price and tick data.
- Research Master $299, Security Master $149, Corporate Actions $149, Buyback Data $79.

All products: https://finzdata.com/shop?ref=github-nautilus-alpha-factory · NautilusTrader data loader: https://github.com/FinzData-com/nautilus-finzdata

## NautilusTrader Integration

FinzData supports integration with NautilusTrader, an independent open-source algorithmic trading platform.

NautilusTrader is developed by Nautech Systems Pty Ltd. FinzData is an independent platform and is not affiliated with, endorsed by, or officially supported by Nautech Systems Pty Ltd.

All trademarks belong to their respective owners.

## License and support

MIT. Support: info@finzdata.com

FinzData is built for AI, quants, data scientists and financial analysts. Clean Data. Real Insights. Real Alpha.
