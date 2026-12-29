#!/usr/bin/env python3
"""Fetch latest daily closes from Yahoo Finance (yfinance) and compute live credit-vs-equity signals.

Writes a compact JSON file (``live.json``) consumed by the interactive dashboard so the "Signal now"
panel updates automatically with traded ETFs (no raw price tables embedded):

  - IG credit vs equity:  LQD (investment-grade corporate bonds) minus IEF (7-10y Treasuries) vs SPY
  - HY credit vs equity:  HYG (high-yield corporate bonds) minus IEF (7-10y Treasuries) vs SPY

Uses the same rolling 63d relative-performance / 252d z-score recipe and ±1.5 entry / ±0.25 exit rule
as ``rv/study.py``. Intended to run on a weekday GitHub Actions schedule in ``rzhao999/credit-equity-desk``.

    python data_tools/update_live.py --out live.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

YEAR = 252
LOOKBACK = 63
WINDOW = 252
ENTRY = 1.5
EXIT = 0.25
TAIL_DAYS = 520
TICKERS = ["SPY", "LQD", "HYG", "IEF", "^TNX", "^VIX"]


def download_closes(period: str = "4y") -> pd.DataFrame:
    # Surface the real Yahoo error (e.g. 429 rate limit) in CI logs instead of empty data.
    try:
        yf.config.debug.hide_exceptions = False
    except Exception:
        pass
    raw = None
    last_exc: Exception | None = None
    for attempt, delay in enumerate((0, 30, 60), start=1):
        if delay:
            print(f"retrying yfinance download in {delay}s (attempt {attempt}/3)")
            time.sleep(delay)
        try:
            raw = yf.download(TICKERS, period=period, auto_adjust=True, progress=False, threads=True)
        except Exception as exc:  # Yahoo rate limits GitHub Actions IPs; back off and retry.
            last_exc = exc
            print(f"yfinance download attempt {attempt}/3 failed: {exc!r}")
            raw = None
            continue
        if raw is not None and not raw.empty:
            break
        print(f"yfinance download attempt {attempt}/3 returned empty data")
    if raw is None or raw.empty:
        raise RuntimeError("yfinance returned empty data") from last_exc
    closes = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
    closes = closes.copy()
    closes.index = pd.to_datetime(closes.index).tz_localize(None).strftime("%Y-%m-%d")
    closes = closes.sort_index().ffill()
    missing = [t for t in ("SPY", "LQD", "HYG", "IEF") if t not in closes.columns or closes[t].dropna().empty]
    if missing:
        raise RuntimeError(f"Missing required tickers from yfinance: {missing}")
    return closes


def compute_pair(credit: pd.Series, treas: pd.Series, equity: pd.Series, label: str, note: str) -> dict:
    df = pd.concat({"c": credit, "t": treas, "e": equity}, axis=1).dropna()
    r_e = df["e"].pct_change()
    r_c = df["c"].pct_change() - df["t"].pct_change()
    vol_e = r_e.rolling(LOOKBACK).std() * np.sqrt(YEAR)
    vol_c = r_c.rolling(LOOKBACK).std() * np.sqrt(YEAR)
    scale = np.sqrt(LOOKBACK / YEAR)
    le = np.log1p(r_e.clip(lower=-0.95)).rolling(LOOKBACK).sum()
    lc = np.log1p(r_c.clip(lower=-0.95)).rolling(LOOKBACK).sum()
    x = le / (vol_e * scale) - lc / (vol_c * scale)
    z = (x - x.rolling(WINDOW).mean()) / x.rolling(WINDOW).std()

    # Position rule (revert: z >= entry -> +1 long credit / short equity; z <= -entry -> -1)
    zs = z.to_numpy(float)
    pos = np.zeros(len(zs), dtype=int)
    cur = 0
    for i, v in enumerate(zs):
        if not np.isfinite(v):
            cur = 0
        elif cur == 0:
            if v >= ENTRY:
                cur = 1
            elif v <= -ENTRY:
                cur = -1
        else:
            if abs(v) <= EXIT:
                cur = 0
            elif cur == 1 and v <= -ENTRY:
                cur = -1
            elif cur == -1 and v >= ENTRY:
                cur = 1
        pos[i] = cur

    tail = pd.DataFrame({"z": z, "pos": pos}, index=df.index).dropna(subset=["z"]).iloc[-TAIL_DAYS:]
    p_arr = tail["pos"].to_numpy(int)
    k = len(p_arr) - 1
    while k > 0 and p_arr[k - 1] == p_arr[-1]:
        k -= 1

    return {
        "label": label,
        "note": note,
        "live": True,
        "date": str(tail.index[-1]),
        "z": round(float(tail["z"].iloc[-1]), 2),
        "pos": int(p_arr[-1]),
        "since": str(tail.index[k]),
        "days": int(len(p_arr) - k),
        "entry": ENTRY,
        "exit": EXIT,
        "dates": tail.index.tolist(),
        "zs": [None if not np.isfinite(v) else round(float(v), 3) for v in tail["z"]],
        "poss": [int(v) for v in tail["pos"]],
    }


def market_regimes(closes: pd.DataFrame) -> dict[str, str]:
    out: dict[str, str] = {}
    spy = closes["SPY"].dropna()
    r_e = spy.pct_change()
    vol = r_e.rolling(63).std() * np.sqrt(YEAR)
    if vol.dropna().size > 252:
        med = vol.rolling(756, min_periods=252).median().iloc[-1]
        out["vol"] = "high" if vol.iloc[-1] > med else "low"
    if spy.size >= 200:
        out["equity_trend"] = "up" if spy.iloc[-1] > spy.rolling(200).mean().iloc[-1] else "down"
    if "^TNX" in closes.columns and closes["^TNX"].dropna().size > 63:
        tnx = closes["^TNX"].dropna()
        out["rates_trend"] = "rising" if tnx.iloc[-1] > tnx.iloc[-64] else "falling"
    if "^VIX" in closes.columns and closes["^VIX"].dropna().size > 0:
        out["VIX"] = f"{closes['^VIX'].dropna().iloc[-1]:.1f}"
    lqd_rel = (closes["LQD"].pct_change() - closes["IEF"].pct_change()).dropna()
    if lqd_rel.size >= 63:
        out["IG credit (63d)"] = "tightening" if lqd_rel.iloc[-63:].sum() > 0 else "widening"
    return out


def build_live() -> dict:
    closes = download_closes()
    signals = [
        compute_pair(closes["LQD"], closes["IEF"], closes["SPY"],
                     "Live · IG credit (LQD vs SPY)", "LQD excess over IEF vs SPY · Yahoo Finance"),
        compute_pair(closes["HYG"], closes["IEF"], closes["SPY"],
                     "Live · HY credit (HYG vs SPY)", "HYG excess over IEF vs SPY · Yahoo Finance"),
    ]
    return {
        "updated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "as_of": signals[0]["date"],
        "source": "Yahoo Finance (LQD, HYG, IEF, SPY)",
        "signals": signals,
        "regimes": market_regimes(closes),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("live.json"))
    args = ap.parse_args()
    payload = build_live()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"wrote {args.out}: as_of={payload['as_of']} ig_z={payload['signals'][0]['z']} hy_z={payload['signals'][1]['z']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
