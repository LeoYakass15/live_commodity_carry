"""
Live paper trading of the carry book, updated every weekend.

Every Friday I take the CT screen (Futures Contract Table) of the 10 commodities and add
the first 3 rows to data/bloomberg/live/friday_ct.csv
(columns: date, market, row, contract, settle). Example: 2026-11-27,CL,1,Jan27,83.08

    python live.py positions   -> last weekend of the month: carry signal and next positions
    python live.py week        -> every weekend: P&L of the week, appended to results/live_pnl.csv

Both commands print a block to paste into LIVE.md.
"""
import sys
import calendar
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import backtest as bt

CAPITAL = 1_000_000       # paper capital in USD
PRICES = "data/bloomberg/live/friday_ct.csv"
POSITIONS = "results/positions_live.csv"
PNL = "results/live_pnl.csv"
MONTHS = {m: i for i, m in enumerate(calendar.month_abbr) if m}   # "Jan" -> 1
# USD value of one point of price, per contract (cents are divided by 100)
POINT_VALUE = {"CL": 1000, "CO": 1000, "NG": 10_000, "HO": 420, "HG": 250,
               "GC": 100, "SI": 5000, "C": 50, "S": 50, "W": 50}


def contract_month(label):
    """'Jan27' -> Timestamp of 1 January 2027 (the delivery month)."""
    return pd.Timestamp(2000 + int(label[3:]), MONTHS[label[:3]], 1)


def last_safe_day(market, label):
    """Last day I can hold the contract. I never hold a contract into expiry or into its
    delivery period. Simple dates, a few days before the exchange rule:
    WTI about the 20th of the month before delivery, Brent end of the month two months before,
    natural gas about the 25th of the month before, heating oil end of the month before,
    metals and grains end of the month before (first notice day)."""
    m = contract_month(label)
    before = m - pd.offsets.MonthEnd(1)                  # last day of the month before delivery
    if market == "CL":
        return before.replace(day=19)
    if market == "CO":
        return m - pd.offsets.MonthEnd(2)
    if market == "NG":
        return before.replace(day=25)
    return before


def last_friday(year, month):
    """Rebalance day. If it is Christmas, the exchanges are closed: the day before."""
    d = pd.Timestamp(year, month, 1) + pd.offsets.MonthEnd(0)
    d = d - pd.Timedelta(days=(d.weekday() - 4) % 7)
    return d - pd.Timedelta(days=1) if (d.month, d.day) == (12, 25) else d


def load_ct():
    return pd.read_csv(PRICES, parse_dates=["date"])


def new_positions():
    ct = load_ct()
    d = ct.date.max()
    today = ct[ct.date == d]
    nxt = d + pd.offsets.MonthBegin(1)                  # first day of next month
    next_rebalance = last_friday(nxt.year, nxt.month)

    rows = []
    for m in bt.MARKETS:
        t = today[today.market == m].sort_values("row")
        f1, f2 = t.iloc[0], t.iloc[1]
        gap = (contract_month(f2.contract).to_period("M") - contract_month(f1.contract).to_period("M")).n
        carry = (f1.settle / f2.settle - 1) * 12 / gap          # same formula as the backtest
        hold = t[[last_safe_day(m, c) > next_rebalance for c in t.contract]].iloc[0]
        rows.append({"market": m, "f1": f1.contract, "f2": f2.contract, "carry": carry,
                     "contract": hold.contract, "price": hold.settle})
    table = pd.DataFrame(rows).set_index("market")

    n = len(table) // 3
    table["weight"] = 0.0
    table.loc[table.carry.nlargest(n).index, "weight"] = 1 / n
    table.loc[table.carry.nsmallest(n).index, "weight"] = -1 / n
    table["notional_usd"] = (table.weight * CAPITAL).round(-3)
    table["contracts"] = (table.notional_usd / (table.price * pd.Series(POINT_VALUE))).round(1)

    start = d + pd.Timedelta(days=3)                            # Monday after the Friday
    out = table.reset_index()[["market", "contract", "price", "carry", "weight", "notional_usd", "contracts"]]
    out.insert(0, "from_date", start.date())
    old = pd.read_csv(POSITIONS) if pd.io.common.file_exists(POSITIONS) else pd.DataFrame()
    pd.concat([old, out]).round(4).to_csv(POSITIONS, index=False)

    print(f"### Positions from Monday {start:%d %B %Y} (held until {next_rebalance:%A %d %B %Y})\n")
    print("| Commodity | F1 / F2 | Carry (ann.) | Position | Contract held | Weight | Notional (USD) | Contracts |")
    print("|---|---|---|---|---|---|---|---|")
    for m, r in table.sort_values("carry", ascending=False).iterrows():
        side = "**Long**" if r.weight > 0 else "**Short**" if r.weight < 0 else "-"
        print(f"| {bt.MARKETS[m][0]} | {r.f1} / {r.f2} | {r.carry:+.1%} | {side} | {r.contract if r.weight else '-'} |"
              f" {r.weight:+.0%} | {r.notional_usd:+,.0f} | {r.contracts if r.weight else 0:+.1f} |")


def weekly_pnl():
    ct = load_ct()
    dates = sorted(ct.date.unique())
    d0, d1 = dates[-2], dates[-1]
    pos = pd.read_csv(POSITIONS, parse_dates=["from_date"])
    pos = pos[pos.from_date <= d1]
    current = pos[pos.from_date == pos.from_date.max()].set_index("market")
    current = current[current.weight != 0]

    def settle(date, m, c):
        x = ct[(ct.date == date) & (ct.market == m) & (ct.contract == c)].settle
        return float(x.iloc[0])

    r = pd.Series({m: settle(d1, m, row.contract) / settle(d0, m, row.contract) - 1 for m, row in current.iterrows()})

    cost_bp = pd.Series({c: bt.MARKETS[c][3] for c in bt.MARKETS}) / 10_000
    cost = 0.0
    if pos.from_date.max() > d0:                         # new positions this week: trading costs
        older = pos[pos.from_date < pos.from_date.max()]
        before = older[older.from_date == older.from_date.max()].set_index("market") if len(older) else None
        for m in bt.MARKETS:
            w_new = current.weight.get(m, 0.0)
            if before is None or before.weight.get(m, 0.0) == 0:
                cost += abs(w_new) * cost_bp[m]
            elif w_new != 0 and before.contract[m] == current.contract[m]:
                cost += abs(w_new - before.weight[m]) * cost_bp[m]
            else:                                         # close the old contract, open the new one
                cost += (abs(before.weight[m]) + abs(w_new)) * cost_bp[m]

    contrib = current.weight * r
    pnl = contrib.sum() - cost
    hist = pd.read_csv(PNL, parse_dates=["date"]) if pd.io.common.file_exists(PNL) else pd.DataFrame()
    hist = pd.concat([hist, pd.DataFrame({"date": [d1], "pnl": [round(pnl, 6)]})])
    hist["cumulative"] = ((1 + hist.pnl).cumprod() - 1).round(6)
    hist.to_csv(PNL, index=False)

    print(f"### Week ending {pd.Timestamp(d1):%d %B %Y}\n")
    print("| Commodity | Position | Contract | Weight | Price change | P&L (USD) |\n|---|---|---|---|---|---|")
    for m, row in current.iterrows():
        side = "Long" if row.weight > 0 else "Short"
        print(f"| {bt.MARKETS[m][0]} | {side} | {row.contract} | {row.weight:+.0%} | {r[m]:+.2%} |"
              f" {contrib[m] * CAPITAL:+,.0f} |")
    print(f"\n**Week: {pnl:+.2%} ({pnl * CAPITAL:+,.0f} USD), costs {cost:.3%}. "
          f"Since launch: {hist.cumulative.iloc[-1]:+.2%}.**")
    live_chart(hist)


def live_chart(hist):
    """Live P&L against what the backtest expects (mean and 1 and 2 standard deviations)."""
    bt_pnl = pd.read_csv("results/monthly_pnl.csv", index_col=0)["pnl"]
    mu, sigma = bt_pnl.mean() * 12 / 52, bt_pnl.std() * np.sqrt(12) / np.sqrt(52)
    weeks = np.arange(0, max(52, len(hist)) + 1)          # the cone covers the first year
    live = np.r_[0, hist.cumulative.values] if len(hist) else np.array([0.0])
    plt.figure(figsize=(8, 4))
    for k, a in [(2, 0.12), (1, 0.25)]:
        plt.fill_between(weeks, mu * weeks - k * sigma * np.sqrt(weeks), mu * weeks + k * sigma * np.sqrt(weeks),
                         color="tab:blue", alpha=a, lw=0)
    plt.plot(weeks, mu * weeks, color="tab:blue", ls="--", label="Backtest expectation (1 and 2 std)")
    plt.plot(np.arange(len(live)), live, color="black", lw=2, marker="o", label="Live")
    plt.axhline(0, color="grey", lw=0.8)
    plt.xlabel("Weeks since launch"); plt.ylabel("Cumulative return"); plt.legend(loc="upper left")
    plt.title("Live vs backtest"); plt.tight_layout(); plt.savefig("results/5_live_vs_backtest.png", dpi=120)
    plt.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "chart":         # empty cone before the first week
        live_chart(pd.DataFrame({"cumulative": []}))
    elif len(sys.argv) > 1 and sys.argv[1] == "positions":
        new_positions()
    else:
        weekly_pnl()
