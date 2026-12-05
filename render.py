#!/usr/bin/env python3
"""Render the Long-Tail Regime Radar static dashboard from a snapshot.

The page is fully static (snapshot data baked in at build time) except
for the optional Phantom wallet widget, which connects client-side
via @solana/web3.js (read-only: connect + balance display, no signing).
"""

import html
from pathlib import Path

CSS = """
:root {
  --bg: #070b10;
  --panel: #0f151d;
  --panel-2: #131b26;
  --border: #1f2a37;
  --text: #e7eef7;
  --muted: #8b9bb0;
  --pos: #45d19a;
  --neg: #ff7b72;
  --neutral: #f2c14e;
  --accent: #9945ff;
  --accent-2: #14f195;
}
* { box-sizing: border-box; }
html { color-scheme: dark; }
body {
  margin: 0;
  min-height: 100vh;
  background: radial-gradient(1100px 560px at 50% -12%, #111d2e 0%, #070b10 58%, #05080c 100%);
  color: var(--text);
  font: 15px/1.55 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}
.wrap { width: min(1120px, 100%); margin: 0 auto; padding: 44px 22px 32px; }
.eyebrow { color: var(--muted); font-size: 11.5px; letter-spacing: .16em; text-transform: uppercase; }
header { margin-bottom: 26px; }
h1 { margin: 7px 0 6px; font-size: clamp(30px, 4vw, 40px); letter-spacing: -.025em; line-height: 1.1; }
.tagline { margin: 0; color: var(--muted); font-size: 14px; max-width: 680px; }
.gauges { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; margin-bottom: 16px; }
.gauge {
  padding: 26px 28px;
  border: 1px solid var(--border);
  border-radius: 18px;
  background: linear-gradient(150deg, var(--panel-2), var(--panel));
  box-shadow: 0 28px 70px -40px rgba(0, 0, 0, .9);
}
.gauge.risk-on { border-color: rgba(69, 209, 154, .4); }
.gauge.risk-off { border-color: rgba(255, 123, 114, .4); }
.gauge.neutral { border-color: rgba(242, 193, 78, .38); }
.gauge .seg { color: var(--muted); font-size: 11.5px; letter-spacing: .14em; text-transform: uppercase; }
.regime-label { margin: 6px 0 8px; font-size: clamp(38px, 5vw, 50px); font-weight: 750; line-height: 1; letter-spacing: -.03em; }
.gauge.risk-on .regime-label { color: var(--pos); }
.gauge.risk-off .regime-label { color: var(--neg); }
.gauge.neutral .regime-label { color: var(--neutral); }
.regime-label .dot { display: inline-block; width: 11px; height: 11px; margin-right: 13px; border-radius: 50%; background: currentColor; box-shadow: 0 0 18px currentColor; vertical-align: .16em; }
.score-head { display: flex; justify-content: space-between; color: var(--muted); font-size: 11.5px; letter-spacing: .1em; text-transform: uppercase; }
.score-value { font-size: 34px; font-weight: 700; font-variant-numeric: tabular-nums; }
.scale { position: relative; height: 8px; margin: 14px 0 8px; border-radius: 999px; background: linear-gradient(90deg, #ff7b72 0%, #f2c14e 50%, #45d19a 100%); opacity: .9; }
.scale-marker { position: absolute; top: 50%; width: 4px; height: 22px; border-radius: 4px; background: #fff; transform: translate(-50%, -50%); box-shadow: 0 0 0 4px rgba(7, 11, 16, .75); }
.scale-labels { display: flex; justify-content: space-between; color: var(--muted); font-size: 11px; }
.gauge .stats { display: flex; gap: 22px; margin-top: 14px; color: var(--muted); font-size: 12.5px; }
.gauge .stats b { display: block; color: var(--text); font-size: 16px; font-variant-numeric: tabular-nums; }
.divergence {
  padding: 18px 22px; margin-bottom: 16px;
  border: 1px solid var(--border); border-radius: 14px; background: var(--panel);
  font-size: 15px;
}
.divergence .k { display: block; color: var(--muted); font-size: 11.5px; letter-spacing: .12em; text-transform: uppercase; margin-bottom: 5px; }
.divergence b { font-variant-numeric: tabular-nums; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(178px, 1fr)); gap: 12px; margin-bottom: 20px; }
.card { padding: 16px 18px; border: 1px solid var(--border); border-radius: 14px; background: var(--panel); }
.card .k { display: block; color: var(--muted); font-size: 11.5px; letter-spacing: .1em; text-transform: uppercase; }
.card .v { display: block; margin-top: 9px; font-size: 23px; font-weight: 650; letter-spacing: -.01em; font-variant-numeric: tabular-nums; }
.card .s { display: block; margin-top: 3px; color: var(--muted); font-size: 12px; }
.panel { overflow: hidden; border: 1px solid var(--border); border-radius: 16px; background: var(--panel); margin-bottom: 20px; }
.panel-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 6px 16px; padding: 17px 20px; border-bottom: 1px solid var(--border); }
.panel-head h2 { margin: 0; font-size: 15px; }
.panel-head span { color: var(--muted); font-size: 12px; }
.two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 20px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
thead th { padding: 10px 14px; border-bottom: 1px solid var(--border); background: #0c1219; color: var(--muted); font-size: 10.5px; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; text-align: right; white-space: nowrap; }
thead th:nth-child(-n+3) { text-align: left; }
tbody td { padding: 10px 14px; border-bottom: 1px solid rgba(31, 42, 55, .55); text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
tbody tr:last-child td { border-bottom: 0; }
td.rank { width: 46px; color: var(--muted); text-align: left; }
td.name { font-weight: 550; text-align: left; }
td.sym { color: var(--muted); font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; text-align: left; }
.pos { color: var(--pos); }
.neg { color: var(--neg); }
.flat { color: var(--muted); }
.solana-panel { border-color: rgba(153, 69, 255, .35); }
.wallet-box { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 18px; padding: 16px 20px; border-top: 1px solid var(--border); }
.wallet-btn {
  appearance: none; border: 0; cursor: pointer; border-radius: 999px;
  padding: 10px 20px; font-size: 14px; font-weight: 650; color: #0b0f14;
  background: linear-gradient(90deg, var(--accent), var(--accent-2));
}
.wallet-btn:disabled { opacity: .55; cursor: default; }
.wallet-status { color: var(--muted); font-size: 13px; font-variant-numeric: tabular-nums; }
.wallet-status b { color: var(--text); }
footer { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 6px 20px; margin-top: 22px; padding-top: 16px; border-top: 1px solid var(--border); color: var(--muted); font-size: 12px; }
footer a { color: var(--muted); }
@media (max-width: 720px) { .wrap { padding: 30px 14px 24px; } }
"""

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Long-Tail Regime Radar - CoinGecko x Superteam</title>
<style>%%CSS%%</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="eyebrow">CoinGecko x Superteam &middot; Trading &amp; Financial Markets</div>
    <h1>Long-Tail Regime Radar</h1>
    <p class="tagline">The majors get a regime score everywhere. The long tail - ranks 101 to 500 -
    is where risk appetite shows up first. This dashboard scores both segments from CoinGecko
    data and surfaces the divergence between them.</p>
  </header>

  <section class="gauges">
    %%HEAD_GAUGE%%
    %%TAIL_GAUGE%%
  </section>

  <section class="divergence">
    <span class="k">Head vs Long-Tail Divergence</span>
    Spread (tail &minus; head): <b>%%SPREAD%%</b> &middot; %%VERDICT%%
  </section>

  <section class="cards">
    <article class="card"><span class="k">Total Market Cap</span><span class="v">%%TOTAL_CAP%%</span><span class="s">%%TOTAL_CAP_CHANGE%% in 24h</span></article>
    <article class="card"><span class="k">24h Volume</span><span class="v">%%TOTAL_VOL%%</span><span class="s">all tracked markets</span></article>
    <article class="card"><span class="k">BTC Dominance</span><span class="v">%%BTC_DOM%%</span><span class="s">ETH %%ETH_DOM%%</span></article>
    <article class="card"><span class="k">Cross-Check vs CMC</span><span class="v">%%XCHECK_MEDIAN%%</span><span class="s">%%XCHECK_NOTE%%</span></article>
  </section>

  <div class="two-col">
    <section class="panel">
      <div class="panel-head"><h2>Long-Tail Gainers (24h)</h2><span>ranks 101-500</span></div>
      <div class="table-wrap"><table>
        <thead><tr><th>#</th><th>Coin</th><th>Symbol</th><th>Price</th><th>24h</th><th>Mkt Cap</th></tr></thead>
        <tbody>%%GAINER_ROWS%%</tbody>
      </table></div>
    </section>
    <section class="panel">
      <div class="panel-head"><h2>Long-Tail Losers (24h)</h2><span>ranks 101-500</span></div>
      <div class="table-wrap"><table>
        <thead><tr><th>#</th><th>Coin</th><th>Symbol</th><th>Price</th><th>24h</th><th>Mkt Cap</th></tr></thead>
        <tbody>%%LOSER_ROWS%%</tbody>
      </table></div>
    </section>
  </div>

  <section class="panel solana-panel">
    <div class="panel-head"><h2>Solana Ecosystem</h2><span>%%SOL_COUNT%% tokens tracked via CoinGecko category</span></div>
    <section class="cards" style="margin:0;padding:16px 20px 4px;">
      <article class="card"><span class="k">Ecosystem Market Cap</span><span class="v">%%SOL_CAP%%</span><span class="s">sum of listed ecosystem tokens</span></article>
      <article class="card"><span class="k">Ecosystem 24h Change</span><span class="v">%%SOL_CHANGE%%</span><span class="s">cap-weighted</span></article>
    </section>
    <div class="table-wrap"><table>
      <thead><tr><th>#</th><th>Coin</th><th>Symbol</th><th>Price</th><th>24h</th><th>Mkt Cap</th></tr></thead>
      <tbody>%%SOL_ROWS%%</tbody>
    </table></div>
    <div class="wallet-box">
      <button class="wallet-btn" id="phantom-btn" type="button">Connect Phantom</button>
      <span class="wallet-status" id="wallet-status">Read-only: shows your address and SOL balance. Nothing is signed or sent.</span>
    </div>
  </section>

  <footer>
    <span>Data provided by <a href="https://www.coingecko.com" target="_blank" rel="noopener">CoinGecko</a> &middot; Cross-check: CoinMarketCap</span>
    <span>Snapshot %%GENERATED_AT%% &middot; Breadth/momentum regime formula, applied per segment</span>
  </footer>
</div>

<script src="https://unpkg.com/@solana/web3.js@1.95.4/lib/index.iife.min.js"></script>
<script>
(function () {
  var btn = document.getElementById('phantom-btn');
  var status = document.getElementById('wallet-status');
  function getProvider() {
    if (window.phantom && window.phantom.solana && window.phantom.solana.isPhantom) return window.phantom.solana;
    if (window.solana && window.solana.isPhantom) return window.solana;
    return null;
  }
  btn.addEventListener('click', async function () {
    var provider = getProvider();
    if (!provider) {
      status.innerHTML = 'Phantom not detected. Install it from <a href="https://phantom.app" target="_blank" rel="noopener">phantom.app</a> to connect.';
      return;
    }
    btn.disabled = true;
    try {
      var resp = await provider.connect();
      var pubkey = resp.publicKey;
      var short = pubkey.toString().slice(0, 4) + '...' + pubkey.toString().slice(-4);
      status.innerHTML = 'Connected: <b>' + short + '</b>';
      if (window.solanaWeb3) {
        try {
          var conn = new solanaWeb3.Connection('https://api.mainnet-beta.solana.com');
          var lamports = await conn.getBalance(pubkey);
          status.innerHTML = 'Connected: <b>' + short + '</b> &middot; Balance: <b>' + (lamports / 1e9).toFixed(4) + ' SOL</b>';
        } catch (e) { /* balance is a bonus; address display already succeeded */ }
      }
    } catch (e) {
      status.textContent = 'Connection rejected in wallet.';
    }
    btn.disabled = false;
  });
})();
</script>
</body>
</html>
"""


def fmt_money(value):
    if value is None:
        return "n/a"
    magnitude = abs(value)
    if magnitude >= 1_000_000_000_000:
        return f"${value / 1_000_000_000_000:,.2f}T"
    if magnitude >= 1_000_000_000:
        return f"${value / 1_000_000_000:,.2f}B"
    if magnitude >= 1_000_000:
        return f"${value / 1_000_000:,.2f}M"
    if magnitude >= 1_000:
        return f"${value / 1_000:,.1f}K"
    return f"${value:,.2f}"


def fmt_price(value):
    if value is None:
        return "n/a"
    if value >= 1:
        return f"${value:,.2f}"
    if value >= 0.01:
        return f"${value:,.4f}"
    text = f"{value:.8f}".rstrip("0").rstrip(".")
    return f"${text}"


def fmt_pct(value):
    if value is None:
        return "n/a"
    return f"{value:+.2f}%"


def pct_class(value):
    if value is None or value == 0:
        return "flat"
    return "pos" if value > 0 else "neg"


def coin_rows(coins):
    rows = []
    for coin in coins:
        pct = coin.get("pct_24h")
        rows.append(
            "<tr>"
            f'<td class="rank">{coin.get("rank") or "-"}</td>'
            f'<td class="name">{html.escape(str(coin.get("name") or "Unknown"))}</td>'
            f'<td class="sym">{html.escape(str(coin.get("symbol") or "?"))}</td>'
            f"<td>{fmt_price(coin.get('price_usd'))}</td>"
            f'<td class="{pct_class(pct)}">{fmt_pct(pct)}</td>'
            f"<td>{fmt_money(coin.get('market_cap_usd'))}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def gauge(segment, title):
    score = float(segment["score"])
    marker = max(0.0, min(100.0, (score + 1.0) * 50.0))
    cls = segment["label"].lower().replace(" ", "-")
    return f"""
    <article class="gauge {cls}">
      <div class="seg">{html.escape(title)}</div>
      <div class="regime-label"><span class="dot"></span>{html.escape(segment['label'])}</div>
      <div class="score-head"><span>Regime score</span><span class="score-value">{score:+.2f}</span></div>
      <div class="scale"><div class="scale-marker" style="left:{marker:.1f}%"></div></div>
      <div class="scale-labels"><span>-1.0 Risk-Off</span><span>0</span><span>+1.0 Risk-On</span></div>
      <div class="stats">
        <span>Breadth<b>{float(segment['breadth']) * 100:.1f}%</b></span>
        <span>Segment cap change<b>{fmt_pct(segment.get('market_cap_change_24h_pct'))}</b></span>
        <span>Coins<b>{segment['coin_count']}</b></span>
      </div>
    </article>"""


def render_dashboard(snapshot, out_path):
    g = snapshot["global"]
    check = snapshot.get("crosscheck") or {}
    if check.get("status") == "ok":
        xcheck_median = f"{check['median_abs_deviation_pct']:.3f}%"
        xcheck_note = (f"median |dev| across {check['matched']} head coins; "
                       f"max {check['max_abs_deviation']['symbol']} "
                       f"{check['max_abs_deviation']['deviation_pct']:+.2f}%")
    else:
        xcheck_median = "pending"
        xcheck_note = check.get("reason", "cross-check unavailable")

    sol = snapshot["solana_ecosystem"]
    page = TEMPLATE
    replacements = {
        "%%CSS%%": CSS,
        "%%HEAD_GAUGE%%": gauge(snapshot["head"], "Head - Top 100"),
        "%%TAIL_GAUGE%%": gauge(snapshot["tail"], "Long Tail - Ranks 101-500"),
        "%%SPREAD%%": f"{snapshot['divergence']['spread_tail_minus_head']:+.2f}",
        "%%VERDICT%%": html.escape(snapshot["divergence"]["verdict"]),
        "%%TOTAL_CAP%%": fmt_money(g.get("total_market_cap_usd")),
        "%%TOTAL_CAP_CHANGE%%": fmt_pct(g.get("market_cap_change_24h_pct")),
        "%%TOTAL_VOL%%": fmt_money(g.get("total_volume_24h_usd")),
        "%%BTC_DOM%%": (f"{g['btc_dominance_pct']:.1f}%"
                        if g.get("btc_dominance_pct") is not None else "n/a"),
        "%%ETH_DOM%%": (f"{g['eth_dominance_pct']:.1f}%"
                        if g.get("eth_dominance_pct") is not None else "n/a"),
        "%%XCHECK_MEDIAN%%": xcheck_median,
        "%%XCHECK_NOTE%%": html.escape(xcheck_note),
        "%%GAINER_ROWS%%": coin_rows(snapshot["tail_movers"]["gainers"]),
        "%%LOSER_ROWS%%": coin_rows(snapshot["tail_movers"]["losers"]),
        "%%SOL_COUNT%%": str(sol["coin_count"]),
        "%%SOL_CAP%%": fmt_money(sol.get("total_market_cap_usd")),
        "%%SOL_CHANGE%%": fmt_pct(sol.get("market_cap_change_24h_pct")),
        "%%SOL_ROWS%%": coin_rows(sol["top"]),
        "%%GENERATED_AT%%": html.escape(snapshot["generated_at"]),
    }
    for token, value in replacements.items():
        page = page.replace(token, value)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
