# Long-Tail Regime Radar

A market-regime dashboard for the **long tail** of crypto — built for the
CoinGecko × Superteam hackathon, *Trading & Financial Markets* track
(Long Tail theme). Submission deadline: 2026-12-15 23:59 UTC.

This project was created from scratch during the hackathon window (1–15 December 2026). The regime-scoring formula is adapted from the author's earlier Regime Radar project; everything else here — the long-tail universe construction, the head-vs-tail divergence view, the Solana ecosystem panel, and all of the code in this repository — is new work built for this event.

## What it does

Regime dashboards almost always score the top of the market. But risk
appetite tends to show up in the long tail first: when capital rotates
into (or out of) smaller names, breadth in ranks 101–500 moves before
the majors do.

Long-Tail Regime Radar applies the breadth/momentum regime formula
(originally built for the Regime Radar project on CoinMarketCap data)
to **two segments side by side**, both computed from CoinGecko data:

- **Head** — market-cap ranks 1–100
- **Long tail** — market-cap ranks 101–500

and reports the **divergence** between them: a tail that scores
materially stronger than the head reads as broadening risk appetite;
a lagging tail reads as flight to quality.

### Scoring formula (per segment)

```
breadth  = share of segment coins with 24h price change > 0
momentum = clamp(segment cap-weighted 24h market-cap change % / 5, -1, 1)
score    = 0.6 * (2 * breadth - 1) + 0.4 * momentum
label    = Risk-On if score >= 0.25, Risk-Off if score <= -0.25, else Neutral
```

Divergence spread = tail score − head score; |spread| ≥ 0.15 is treated
as a meaningful lead/lag signal.

## Setup

No third-party Python dependencies (standard library only), Python 3.11+.

```bash
cp .env.example .env   # optional at this stage; see below
python3 build.py       # fetch -> snapshot -> render
```

Outputs:

- `data/snapshot.json` — the archived data snapshot (regime scores,
  divergence, long-tail movers, Solana ecosystem aggregate, CMC
  cross-check)
- `web/index.html` — the static dashboard; open it directly in a browser
  (`file:///data/home/coingecko-longtail/web/index.html` on the build box)

### Configuration (.env)

| Variable | Purpose |
|---|---|
| `COINGECKO_API_KEY` | CoinGecko API key. On the build box a Pro key is already provisioned in `.env` (placed there out-of-band); public endpoints also work without a key at lower rate limits. |
| `COINGECKO_API_PLAN` | `demo` (default, `x-cg-demo-api-key` on the public host) or `pro` (`x-cg-pro-api-key` on `pro-api.coingecko.com`). |
| `COINGECKO_BASE` | Optional base-URL override (e.g. `https://pro-api.coingecko.com/api/v3`); when set, the auth header is chosen automatically from the host. The provisioned `.env` uses this with the Pro host. |
| `CMC_API_KEY` | Optional override for the cross-check. By default the builder reads the key at runtime from the sibling RegimeMCP project's `.env` (read-only reference) and never copies it into this project. |

The builder throttles CoinGecko calls (≥ 8 s apart) and caches every raw
response under `cache/` for 30 minutes. On HTTP 429 it stops calling
the API immediately and falls back to a stale cache if one exists.

## How CoinGecko API is used

CoinGecko is the product's core data source — every number on the
dashboard originates from it:

- `GET /coins/markets` (paged, 250/page) — the ranked universe; split
  into head (1–100) and long tail (101–500); provides price, market
  cap and 24h % change for breadth, momentum and the movers tables.
- `GET /global` — total market cap, 24h market-cap change, BTC/ETH
  dominance, total volume.
- `GET /coins/markets?category=solana-ecosystem` — the Solana
  ecosystem panel (aggregate cap, cap-weighted 24h change, top tokens).

CoinMarketCap is used only as a **secondary cross-check**: head prices
are compared against CMC `listings/latest`, and the median/max absolute
deviation is published in the snapshot (`crosscheck`) and on the
dashboard. No CMC data drives the regime scores.

## How Solana is used

Two touchpoints:

1. **Solana ecosystem regime panel** — the dashboard aggregates every
   token CoinGecko tags with the `solana-ecosystem` category (total
   listed market cap, cap-weighted 24h change, top-10 constituents),
   giving the Solana ecosystem its own market snapshot next to the
   head/tail regime gauges.
2. **Phantom wallet connect (read-only)** — the dashboard loads
   `@solana/web3.js` and connects to the visitor's Phantom wallet to
   display the connected address and its live SOL balance from Solana
   mainnet. It never requests signatures and never sends transactions.

## Attribution

Data provided by [CoinGecko](https://www.coingecko.com). The dashboard
footer carries the "Data provided by CoinGecko" attribution with a link,
per CoinGecko's brand/attribution guidelines. Cross-check data:
CoinMarketCap.

## Project layout

```
build.py            fetch + regime engine + CMC cross-check + snapshot
render.py           snapshot -> web/index.html (static dashboard)
data/snapshot.json  archived snapshot produced by the latest build
web/index.html      generated dashboard (open in a browser)
cache/              raw API response cache (git-ignored)
.env.example        configuration template (.env itself is git-ignored)
```

## Screenshots

![Dashboard — head vs long-tail regime gauges](screenshots/01-dashboard.png)

![Long-tail movers — top gainers and losers in ranks 101–500](screenshots/02-longtail.png)

![Solana ecosystem panel](screenshots/03-solana.png)

## Status

Data layer, regime engine, cross-check, Solana panel and dashboard are
live with real data, and the code is public in this repository. Demo
video and the GitHub Pages deployment follow in phase 2.
