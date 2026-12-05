#!/usr/bin/env python3
"""Long-Tail Regime Radar - phase 1 builder.

Fetches CoinGecko market data, computes regime scores for the head
(top 100 by market cap) and the long tail (ranks 101-500) using the
Regime Radar breadth/momentum formula, cross-checks head prices
against CoinMarketCap, aggregates the Solana ecosystem, writes a
JSON snapshot and renders a static dashboard.

Formula (identical to /data/home/cmc-regime-radar/regime_radar.py):
    breadth  = share of coins in the segment with pct_change_24h > 0
    momentum = clamp(segment_market_cap_change_24h_pct / 5, -1, 1)
    score    = 0.6 * (2 * breadth - 1) + 0.4 * momentum
    label    = Risk-On if score >= 0.25, Risk-Off if score <= -0.25,
               else Neutral
The original used the global market-cap change as the momentum input;
here each segment uses its own cap-weighted 24h market-cap change,
which is the direct per-segment analogue.

Discipline:
- CoinGecko calls are throttled (>= CALL_GAP seconds apart) and every
  raw response is cached on disk under cache/ (CACHE_TTL seconds).
- On HTTP 429 the builder stops hitting the API immediately and
  falls back to a stale cache file if one exists; otherwise it aborts.
- The CMC key is read at runtime from the RegimeMCP project .env
  (read-only reference) or from this project's own .env / environment.
  It is never written into any project file or printed.
"""

import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = Path(__file__).resolve().parent
CACHE_DIR = BASE / "cache"
DATA_DIR = BASE / "data"
WEB_DIR = BASE / "web"

CACHE_TTL = 1800          # seconds; cached responses younger than this are reused
CALL_GAP = 8.0            # seconds between live CoinGecko calls

CG_PUBLIC = "https://api.coingecko.com/api/v3"
CG_PRO = "https://pro-api.coingecko.com/api/v3"
CMC_BASE = "https://pro-api.coinmarketcap.com"
CMC_ENV_PATH = Path("/data/home/cmc-regime-mcp/.env")

RISK_ON_THRESHOLD = 0.25
RISK_OFF_THRESHOLD = -0.25

_last_cg_call = [0.0]


class RateLimited(Exception):
    pass


def load_env_file(path):
    values = {}
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return values


PROJECT_ENV = load_env_file(BASE / ".env")


def env_value(name):
    if os.environ.get(name):
        return os.environ[name]
    return PROJECT_ENV.get(name) or None


def cmc_api_key():
    key = env_value("CMC_API_KEY")
    if key:
        return key
    return load_env_file(CMC_ENV_PATH).get("CMC_API_KEY")


def http_get_json(url, headers=None, timeout=30):
    request = Request(url, headers=headers or {})
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300].strip()
        except Exception:
            pass
        if exc.code == 429:
            raise RateLimited(f"HTTP 429 for {url}: {detail}") from exc
        raise RuntimeError(f"HTTP {exc.code} for {url}: {detail}") from exc


def cg_config():
    key = env_value("COINGECKO_API_KEY")
    plan = (env_value("COINGECKO_API_PLAN") or "").lower()
    base_override = env_value("COINGECKO_BASE")
    if base_override:
        base = base_override.rstrip("/")
        if key:
            header = ("x-cg-pro-api-key" if "pro-api" in base
                      else "x-cg-demo-api-key")
            return base, {header: key}
        return base, {}
    if key and plan == "pro":
        return CG_PRO, {"x-cg-pro-api-key": key}
    if key:
        return CG_PUBLIC, {"x-cg-demo-api-key": key}
    return CG_PUBLIC, {}


def cg_get(path, params, cache_name):
    """CoinGecko GET with disk cache, throttling and 429 stop rule."""
    cache_file = CACHE_DIR / cache_name
    if cache_file.exists():
        age = time.time() - cache_file.stat().st_mtime
        if age < CACHE_TTL:
            print(f"[cg] cache hit {cache_name} (age {int(age)}s)")
            return json.loads(cache_file.read_text(encoding="utf-8")), "cache"
    base, headers = cg_config()
    headers = {"Accept": "application/json", **headers}
    url = base + path + ("?" + urlencode(params) if params else "")
    wait = CALL_GAP - (time.time() - _last_cg_call[0])
    if wait > 0:
        print(f"[cg] throttling {wait:.1f}s before {path}")
        time.sleep(wait)
    try:
        payload = http_get_json(url, headers=headers)
    except RateLimited:
        print(f"[cg] RATE LIMITED on {path} - stopping live calls")
        if cache_file.exists():
            print(f"[cg] falling back to stale cache {cache_name}")
            return json.loads(cache_file.read_text(encoding="utf-8")), "stale-cache"
        raise
    _last_cg_call[0] = time.time()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(payload), encoding="utf-8")
    print(f"[cg] live fetch {path} -> cached as {cache_name}")
    return payload, "live"


def as_float(value):
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def normalise_markets(payload):
    coins = []
    for item in payload or []:
        coins.append({
            "id": item.get("id"),
            "rank": item.get("market_cap_rank"),
            "name": item.get("name") or "Unknown",
            "symbol": (item.get("symbol") or "?").upper(),
            "price_usd": as_float(item.get("current_price")),
            "market_cap_usd": as_float(item.get("market_cap")),
            "volume_24h_usd": as_float(item.get("total_volume")),
            "pct_24h": as_float(item.get("price_change_percentage_24h")),
            "pct_7d": as_float(item.get("price_change_percentage_7d_in_currency")),
        })
    return coins


def segment_regime(coins, universe_label):
    valid = [c for c in coins
             if c["pct_24h"] is not None and c["market_cap_usd"]]
    if not valid:
        raise ValueError(f"no usable coins for segment {universe_label}")
    breadth = sum(1 for c in valid if c["pct_24h"] > 0) / len(valid)
    cap_now = sum(c["market_cap_usd"] for c in valid)
    cap_then = sum(
        c["market_cap_usd"] / (1.0 + c["pct_24h"] / 100.0)
        for c in valid if c["pct_24h"] > -100.0
    )
    change_pct = (cap_now / cap_then - 1.0) * 100.0 if cap_then else 0.0
    momentum = max(-1.0, min(1.0, change_pct / 5.0))
    score = 0.6 * (2.0 * breadth - 1.0) + 0.4 * momentum
    if score >= RISK_ON_THRESHOLD:
        label = "Risk-On"
    elif score <= RISK_OFF_THRESHOLD:
        label = "Risk-Off"
    else:
        label = "Neutral"
    return {
        "universe": universe_label,
        "coin_count": len(valid),
        "breadth": round(breadth, 4),
        "market_cap_usd": round(cap_now, 2),
        "market_cap_change_24h_pct": round(change_pct, 4),
        "momentum": round(momentum, 4),
        "score": round(score, 4),
        "label": label,
    }


def cmc_head_prices(api_key):
    url = CMC_BASE + "/v1/cryptocurrency/listings/latest?" + urlencode({
        "start": 1, "limit": 100, "sort": "market_cap", "convert": "USD",
    })
    payload = http_get_json(url, headers={
        "X-CMC_PRO_API_KEY": api_key, "Accept": "application/json",
    })
    prices = {}
    for item in payload.get("data") or []:
        symbol = (item.get("symbol") or "").upper()
        usd = (item.get("quote") or {}).get("USD") or {}
        price = as_float(usd.get("price"))
        if symbol and price and symbol not in prices:
            prices[symbol] = price
    return prices


def crosscheck(head_coins):
    key = cmc_api_key()
    if not key:
        return {"provider": "CoinMarketCap", "status": "skipped",
                "reason": "CMC_API_KEY not available"}
    try:
        cmc = cmc_head_prices(key)
    except Exception as exc:  # keep the build alive; record the failure
        return {"provider": "CoinMarketCap", "status": "error",
                "reason": str(exc)[:200]}
    deviations = []
    for coin in head_coins:
        cmc_price = cmc.get(coin["symbol"])
        if cmc_price and coin["price_usd"]:
            dev = (coin["price_usd"] - cmc_price) / cmc_price * 100.0
            deviations.append({"symbol": coin["symbol"],
                               "coingecko_usd": coin["price_usd"],
                               "cmc_usd": cmc_price,
                               "deviation_pct": round(dev, 4)})
    if not deviations:
        return {"provider": "CoinMarketCap", "status": "error",
                "reason": "no overlapping symbols"}
    abs_devs = [abs(d["deviation_pct"]) for d in deviations]
    worst = max(deviations, key=lambda d: abs(d["deviation_pct"]))
    return {
        "provider": "CoinMarketCap",
        "status": "ok",
        "method": "CoinGecko head (top 100) prices vs CMC listings/latest "
                  "top 100, matched by symbol (highest-ranked CMC entry).",
        "matched": len(deviations),
        "median_abs_deviation_pct": round(statistics.median(abs_devs), 4),
        "mean_abs_deviation_pct": round(statistics.mean(abs_devs), 4),
        "max_abs_deviation": {"symbol": worst["symbol"],
                              "deviation_pct": worst["deviation_pct"]},
    }


def solana_ecosystem():
    coins, sources = [], []
    for page in range(1, 11):
        payload, source = cg_get(
            "/coins/markets",
            {"vs_currency": "usd", "category": "solana-ecosystem",
             "order": "market_cap_desc", "per_page": 250, "page": page,
             "sparkline": "false"},
            f"cg_solana_ecosystem_p{page}.json",
        )
        sources.append(source)
        batch = normalise_markets(payload)
        coins.extend(batch)
        if len(batch) < 250:
            break
    valid = [c for c in coins if c["market_cap_usd"]]
    total_cap = sum(c["market_cap_usd"] for c in valid)
    cap_then = sum(
        c["market_cap_usd"] / (1.0 + c["pct_24h"] / 100.0)
        for c in valid if c["pct_24h"] is not None and c["pct_24h"] > -100.0
    )
    change_pct = (total_cap / cap_then - 1.0) * 100.0 if cap_then else 0.0
    top = sorted(valid, key=lambda c: c["market_cap_usd"], reverse=True)[:10]
    return {
        "source": sources,
        "coin_count": len(valid),
        "total_market_cap_usd": round(total_cap, 2),
        "market_cap_change_24h_pct": round(change_pct, 4),
        "note": "Sum over tokens CoinGecko tags with the solana-ecosystem "
                "category (listed universe, not a chain-level metric). "
                "Aggregated over the top 2,500 by market cap; the "
                "remaining tagged tokens are dust by value.",
        "top": top,
    }, coins


def main():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    sources = {}

    markets, src = [], []
    for page in (1, 2):
        payload, source = cg_get(
            "/coins/markets",
            {"vs_currency": "usd", "order": "market_cap_desc",
             "per_page": 250, "page": page, "sparkline": "false",
             "price_change_percentage": "7d"},
            f"cg_markets_p{page}.json",
        )
        src.append(source)
        markets.extend(normalise_markets(payload))
    sources["coingecko_markets"] = src

    global_payload, gsrc = cg_get("/global", {}, "cg_global.json")
    sources["coingecko_global"] = gsrc
    gdata = (global_payload or {}).get("data") or {}
    total_cap = (gdata.get("total_market_cap") or {}).get("usd")
    dominance = gdata.get("market_cap_percentage") or {}
    global_metrics = {
        "total_market_cap_usd": as_float(total_cap),
        "total_volume_24h_usd": as_float(
            (gdata.get("total_volume") or {}).get("usd")),
        "market_cap_change_24h_pct": as_float(
            gdata.get("market_cap_change_percentage_24h_usd")),
        "btc_dominance_pct": as_float(dominance.get("btc")),
        "eth_dominance_pct": as_float(dominance.get("eth")),
        "active_cryptocurrencies": gdata.get("active_cryptocurrencies"),
    }

    ranked = [c for c in markets if c["rank"]]
    ranked.sort(key=lambda c: c["rank"])
    head = [c for c in ranked if c["rank"] <= 100]
    tail = [c for c in ranked if 101 <= c["rank"] <= 500]

    head_regime = segment_regime(head, "Head - market cap ranks 1-100")
    tail_regime = segment_regime(tail, "Long tail - market cap ranks 101-500")

    spread = round(tail_regime["score"] - head_regime["score"], 4)
    if spread >= 0.15:
        verdict = ("Long tail is leading: risk appetite is broadening "
                   "beyond the majors.")
    elif spread <= -0.15:
        verdict = ("Long tail is lagging: capital is concentrating in "
                   "large caps (flight to quality).")
    else:
        verdict = "Head and long tail are broadly in sync."
    divergence = {
        "spread_tail_minus_head": spread,
        "head_label": head_regime["label"],
        "tail_label": tail_regime["label"],
        "verdict": verdict,
    }

    tail_valid = [c for c in tail if c["pct_24h"] is not None]
    gainers = sorted(tail_valid, key=lambda c: c["pct_24h"], reverse=True)[:10]
    losers = sorted(tail_valid, key=lambda c: c["pct_24h"])[:10]

    solana, _ = solana_ecosystem()
    sources["coingecko_solana_ecosystem"] = solana.pop("source")

    check = crosscheck(head)

    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": sources,
        "global": global_metrics,
        "head": head_regime,
        "tail": tail_regime,
        "divergence": divergence,
        "tail_movers": {"gainers": gainers, "losers": losers},
        "solana_ecosystem": solana,
        "crosscheck": check,
    }
    out = DATA_DIR / "snapshot.json"
    out.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(f"[build] snapshot written to {out}")

    from render import render_dashboard
    html_path = render_dashboard(snapshot, WEB_DIR / "index.html")
    print(f"[build] dashboard written to {html_path}")
    print(json.dumps({
        "head": head_regime, "tail": tail_regime,
        "divergence": divergence, "crosscheck": check,
        "solana": {k: solana[k] for k in
                   ("coin_count", "total_market_cap_usd",
                    "market_cap_change_24h_pct")},
    }, indent=2))


if __name__ == "__main__":
    try:
        main()
    except RateLimited as exc:
        print(f"[build] ABORTED: {exc}", file=sys.stderr)
        sys.exit(2)
