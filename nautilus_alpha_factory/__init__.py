"""nautilus-FinzData Alpha Factory: Alpha Factory by FinzData, inside NautilusTrader.

    from nautilus_alpha_factory import AlphaFactory, run_in_nautilus

    af = AlphaFactory()                                   # FINZDATA_API_KEY from the environment
    spec = af.strategy("equity-index-futures-rotation-6-month-momentum-top-2-of-7-0a7087")["spec"]
    print(af.check(spec=spec)["verdict"])                 # 7 automatic checks: "holds up", "fragile" or "not enough evidence"
    server = af.backtest(spec)                            # the same spec on Alpha Factory's servers
    local = run_in_nautilus(spec)                         # event-driven re-run in NautilusTrader on FinzData bars
"""
from __future__ import annotations

import json
import math
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

__version__ = "0.1.0"
API = "https://api.finzdata.com"
VENUE = "FINZDATA"


def _ssl_context():
    try:  # certifi ships with nautilus-finzdata's HTTP stack; python.org macOS builds have no system CA bundle
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


class AlphaFactoryError(RuntimeError):
    """An Alpha Factory request was refused or failed; the message carries the server's explanation."""


class AlphaFactory:
    """Alpha Factory by FinzData over HTTPS: Hub strategies, server-side backtests and the 7-check verdict."""

    def __init__(self, api_key: str | None = None, base_url: str = API, timeout: float = 60.0):
        self.api_key = api_key if api_key is not None else os.environ.get("FINZDATA_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(self, method: str, path: str, body: dict | None = None):
        headers = {"Accept": "application/json", "User-Agent": f"nautilus-finzdata-alpha-factory/{__version__}"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=_ssl_context()) as r:
                payload = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            try:
                payload = json.loads(e.read().decode())
            except Exception:
                raise AlphaFactoryError(f"HTTP {e.code} from {path}") from None
            if not (isinstance(payload, dict) and payload.get("ok") is False):
                raise AlphaFactoryError(f"HTTP {e.code} from {path}: {payload}") from None
        if isinstance(payload, dict) and payload.get("ok") is False:
            err = payload.get("error") or {}
            msg = err.get("message") if isinstance(err, dict) else str(err)
            hint = err.get("hint") if isinstance(err, dict) else None
            raise AlphaFactoryError(" ".join(x for x in (msg, hint) if x) or str(payload))
        if isinstance(payload, dict) and "ok" in payload and "result" in payload:
            return payload["result"]
        return payload

    # Hub strategies -------------------------------------------------------------------------------------------
    def strategies(self, limit: int = 20, **params) -> list[dict]:
        """Published FinzData Hub strategies (slug, title, family, universe, out-of-sample record)."""
        q = urllib.parse.urlencode({"limit": limit, **params})
        out = self._request("GET", f"/v1/hub/strategies?{q}")
        return out.get("items", out) if isinstance(out, dict) else out

    def strategy(self, slug: str) -> dict:
        """One Hub strategy with its full spec, backtest result and forward record."""
        return self._request("GET", f"/v1/hub/s/{urllib.parse.quote(slug)}")

    # Backtests and checks -------------------------------------------------------------------------------------
    def check(self, spec: dict | None = None, slug: str | None = None, run_id: str | None = None) -> dict:
        """The 7 automatic checks (costs doubled, settings moved, survivorship, two halves, benchmark, evidence,
        deflated Sharpe) with a verdict: "holds up", "fragile" or "not enough evidence"."""
        body = {k: v for k, v in (("spec", spec), ("slug", slug), ("run_id", run_id)) if v is not None}
        if len(body) != 1:
            raise ValueError("pass exactly one of spec=, slug= or run_id=")
        return self._request("POST", "/v1/backtest/checks", body)

    def backtest(self, spec: dict, poll_seconds: float = 5.0, timeout: float = 900.0) -> dict:
        """Run a spec on Alpha Factory's servers (point-in-time data, costs applied) and return the result:
        run_id, stats (cagr, vol, sharpe, max_drawdown, turnover), benchmark_stats and equity_curve."""
        job = self._request("POST", "/v1/backtest/jobs", {"kind": "run", "spec": spec})
        job_id = job.get("job_id")
        if not job_id:
            return job
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(max(1.0, float(job.get("poll_after_seconds") or poll_seconds)))
            job = self._request("GET", f"/v1/backtest/jobs/{job_id}")
            status = str(job.get("status", "")).lower()
            if job.get("result") is not None and status not in ("queued", "running"):
                return job["result"]
            if status in ("failed", "error", "refused"):
                raise AlphaFactoryError(job.get("error") or f"backtest job {job_id} {status}")
        raise AlphaFactoryError(f"backtest job {job_id} still running after {timeout:.0f}s")


# NautilusTrader side ----------------------------------------------------------------------------------------
def _symbols(spec: dict) -> tuple[list[str], list[str]]:
    uni = spec.get("universe")
    if not isinstance(uni, (list, tuple)):
        raise ValueError(f"universe {uni!r} is a whole-market universe: run it with AlphaFactory.backtest(); "
                         "NautilusTrader re-runs need an explicit list of symbols")
    stocks = [s for s in uni if not str(s).startswith("/")]
    futures = [str(s)[1:] for s in uni if str(s).startswith("/")]
    return stocks, futures


def bar_types_for(spec: dict, venue: str = VENUE) -> list[str]:
    stocks, futures = _symbols(spec)
    return ([f"{s}.{venue}-1-DAY-LAST-EXTERNAL" for s in stocks]
            + [f"{r}.c.0.{venue}-1-DAY-LAST-EXTERNAL" for r in futures])


def fill_catalog(spec: dict, path: str = "catalog", loader=None) -> list[str]:
    """Write the spec's instruments and daily bars into a NautilusTrader ParquetDataCatalog, including the
    look-back warm-up before spec['start']. Returns the bar types to subscribe to."""
    import pandas as pd
    from nautilus_finzdata import FinzDataLoader

    stocks, futures = _symbols(spec)
    sig = spec.get("signal") or {}
    warm = int(sig.get("lookback", 252)) + int(sig.get("skip", 0)) + 5
    start = (pd.Timestamp(spec["start"]) - pd.Timedelta(days=math.ceil(warm * 1.5))).strftime("%Y-%m-%d")
    end = spec.get("end") or pd.Timestamp.today().strftime("%Y-%m-%d")
    (loader or FinzDataLoader()).to_catalog(path, symbols=stocks, start=start, end=end, futures=futures)
    return bar_types_for(spec)


def _strategy_classes():
    import pandas as pd
    from nautilus_trader.config import StrategyConfig
    from nautilus_trader.model.data import Bar, BarType
    from nautilus_trader.model.enums import OrderSide
    from nautilus_trader.trading.strategy import Strategy

    class MomentumRotationConfig(StrategyConfig, frozen=True):
        bar_types: tuple[str, ...]
        lookback: int = 126
        skip: int = 0
        top_n: int = 2
        trade_start: str | None = None
        gross: float = 0.98

    class MomentumRotation(Strategy):
        """Alpha Factory's momentum spec, event-driven: on the first bar of each month, rank every instrument by
        its return over `lookback` sessions (ending `skip` sessions ago) using closes through the prior session,
        hold the top `top_n` equally weighted, sell the rest."""

        def __init__(self, config: MomentumRotationConfig):
            super().__init__(config)
            self._bts = [BarType.from_str(b) for b in config.bar_types]
            self._closes = {bt.instrument_id: [] for bt in self._bts}
            self._last_day = None
            self._trade_start = pd.Timestamp(config.trade_start).date() if config.trade_start else None
            self.equity_curve: list[tuple[str, float]] = []

        def on_start(self):
            for bt in self._bts:
                self.subscribe_bars(bt)

        def _equity(self) -> float:
            venue = self._bts[0].instrument_id.venue
            account = self.portfolio.account(venue)
            bal = account.balance_total()
            eq = float(bal.as_double()) if bal is not None else 0.0
            for m in (self.portfolio.unrealized_pnls(venue) or {}).values():
                eq += float(m.as_double())
            return eq

        def on_bar(self, bar: Bar):
            day = pd.Timestamp(bar.ts_event, unit="ns", tz="UTC").tz_convert("America/New_York").date()
            if self._last_day is not None and day != self._last_day:
                if self._trade_start is None or self._last_day >= self._trade_start:
                    self.equity_curve.append((self._last_day.isoformat(), self._equity()))
                if (day.year, day.month) != (self._last_day.year, self._last_day.month):
                    self._rebalance(day)
            self._closes[bar.bar_type.instrument_id].append(float(bar.close))
            self._last_day = day

        def _rebalance(self, day):
            if self._trade_start is not None and day < self._trade_start:
                return
            cfg = self.config
            need = cfg.lookback + cfg.skip + 1
            moms = {}
            for iid, c in self._closes.items():
                if len(c) >= need and c[-1 - cfg.skip - cfg.lookback] > 0:
                    moms[iid] = c[-1 - cfg.skip] / c[-1 - cfg.skip - cfg.lookback] - 1.0
            if not moms:
                return
            picks = set(sorted(moms, key=moms.get, reverse=True)[: cfg.top_n])
            target = self._equity() * cfg.gross / max(1, len(picks))
            deltas = []
            for iid, c in self._closes.items():
                if not c:
                    continue
                inst = self.cache.instrument(iid)
                mult = float(inst.multiplier) if getattr(inst, "multiplier", None) is not None else 1.0
                want = int(target / (c[-1] * mult)) if iid in picks else 0
                have = int(self.portfolio.net_position(iid))
                if want != have:
                    deltas.append((want - have, iid, inst))
            for delta, iid, inst in sorted(deltas, key=lambda d: d[0]):  # sells first, then buys
                self.submit_order(self.order_factory.market(
                    instrument_id=iid, order_side=OrderSide.BUY if delta > 0 else OrderSide.SELL,
                    quantity=inst.make_qty(abs(delta))))

    return MomentumRotationConfig, MomentumRotation


def momentum_strategy(spec: dict, bar_types: list[str] | None = None):
    """A NautilusTrader Strategy implementing an Alpha Factory momentum spec (signal type "momentum", monthly
    rebalance, long only)."""
    sig = spec.get("signal") or {}
    if sig.get("type") != "momentum" or spec.get("rebalance", "M") != "M" or spec.get("side", "long") != "long":
        raise ValueError("this release re-runs monthly long-only momentum specs in NautilusTrader; run other "
                         "families with AlphaFactory.backtest()")
    Config, Strat = _strategy_classes()
    return Strat(Config(bar_types=tuple(bar_types or bar_types_for(spec)), lookback=int(sig.get("lookback", 126)),
                        skip=int(sig.get("skip", 0)), top_n=int(spec.get("top_n", 1)), trade_start=spec.get("start")))


def stats(curve: list[tuple[str, float]]) -> dict:
    """CAGR, annualised vol, Sharpe (no risk-free rate) and max drawdown from a daily equity curve."""
    eq = [e for _, e in curve if e > 0]
    if len(eq) < 3:
        return {}
    rets = [eq[i] / eq[i - 1] - 1 for i in range(1, len(eq))]
    mu = sum(rets) / len(rets)
    sd = math.sqrt(sum((r - mu) ** 2 for r in rets) / max(1, len(rets) - 1))
    peak, mdd = eq[0], 0.0
    for e in eq:
        peak = max(peak, e)
        mdd = min(mdd, e / peak - 1)
    return {"cagr": (eq[-1] / eq[0]) ** (252 / len(rets)) - 1, "vol": sd * math.sqrt(252),
            "sharpe": (mu / sd * math.sqrt(252)) if sd else float("nan"), "max_drawdown": mdd,
            "n_days": len(eq), "final_equity": eq[-1] / eq[0]}


def run_in_nautilus(spec: dict, catalog_path: str = "catalog", fill: bool = True, starting_cash: float = 1_000_000.0,
                    log_level: str = "ERROR") -> dict:
    """Fill a catalog for the spec (unless fill=False), run it in a NautilusTrader BacktestEngine on a margin
    account and return {"stats": ..., "equity_curve": ..., "fills": n}."""
    from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig
    from nautilus_trader.config import LoggingConfig
    from nautilus_trader.model.currencies import USD
    from nautilus_trader.model.enums import AccountType, OmsType
    from nautilus_trader.model.identifiers import Venue
    from nautilus_trader.model.objects import Money
    from nautilus_trader.persistence.catalog import ParquetDataCatalog

    bar_types = fill_catalog(spec, catalog_path) if fill else bar_types_for(spec)
    catalog = ParquetDataCatalog(catalog_path)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level=log_level)))
    engine.add_venue(venue=Venue(VENUE), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     base_currency=USD, starting_balances=[Money(starting_cash, USD)])
    wanted = {bt.split("-")[0] for bt in bar_types}
    for inst in catalog.instruments():
        if str(inst.id) in wanted:
            engine.add_instrument(inst)
    for bt in bar_types:
        bars = catalog.bars(bar_types=[bt])
        if bars:
            engine.add_data(bars)
    strat = momentum_strategy(spec, bar_types)
    engine.add_strategy(strat)
    engine.run()
    fills = len(engine.trader.generate_order_fills_report())
    curve = list(strat.equity_curve)
    engine.dispose()
    return {"stats": stats(curve), "equity_curve": curve, "fills": fills}


__all__ = ["AlphaFactory", "AlphaFactoryError", "fill_catalog", "bar_types_for", "momentum_strategy",
           "run_in_nautilus", "stats", "__version__"]
