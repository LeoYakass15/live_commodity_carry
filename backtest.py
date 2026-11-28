"""
Commodity carry on 10 futures (Koijen, Moskowitz, Pedersen and Vrugt, 2018).

Rule: each month-end, carry = (F1 - F2) / F2, annualised.
Long the 3 commodities with the highest carry (backwardation),
short the 3 with the lowest carry (contango), equal weights, held one month.

Run:  python backtest.py
Data: monthly Bloomberg prices of the 1st and 2nd contract (data/bloomberg/, not published).
"""
import glob
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import norm, skew, kurtosis

# ---------------------------------------------------------------- settings
ALL = list(range(1, 13))
MARKETS = {  # code: (name, sector, contract months of the generic chain, one-way cost in bp)
    "CL": ("WTI crude oil", "Energy", ALL, 2),
    "CO": ("Brent crude oil", "Energy", ALL, 2),
    "NG": ("Natural gas", "Energy", ALL, 5),
    "HO": ("Heating oil", "Energy", ALL, 4),
    "HG": ("Copper", "Metals", [3, 5, 7, 9, 12], 3),
    "GC": ("Gold", "Metals", [2, 4, 6, 8, 10, 12], 1),
    "SI": ("Silver", "Metals", [3, 5, 7, 9, 12], 3),
    "C": ("Corn", "Grains", [3, 5, 7, 9, 12], 5),
    "S": ("Soybeans", "Grains", [1, 3, 5, 7, 8, 9, 11], 3),
    "W": ("Wheat", "Grains", [3, 5, 7, 9, 12], 4),
}
START = "2010-02"              # first month with the 10 markets
REPLICATION_END = "2012-12-31"  # the paper's data ends in 2012: 2013-2026 is out-of-sample


# ---------------------------------------------------------------- 1. data
def load_prices(code, contract):
    file = glob.glob(f"data/bloomberg/{code.lower()}{contract}_monthly_*.csv")[0]
    return pd.read_csv(file, index_col=0, parse_dates=True)["last"]


def next_contract(code, month):
    """First month of the chain strictly after `month` (1-12, wraps to next year)."""
    chain = MARKETS[code][2]
    later = [m for m in chain if m > month]
    return later[0] if later else chain[0]


def months_between_f1_f2(code, month):
    """At the end of `month`, the contract of `month` has expired (it expires during its own
    month for metals and grains, the month before for energy). So F1 is the next contract
    of the chain and F2 the one after. Energy: one contract every month, so always 1."""
    if MARKETS[code][2] == ALL:
        return 1
    f1 = next_contract(code, month)
    f2 = next_contract(code, f1)
    return (f2 - f1) % 12


def rolled_return(code, x1, x2):
    """Monthly return of a trader who always holds the 1st contract.
    In a roll month the old contract has expired, so the contract that is F1 at the end
    of the month was F2 last month: return = X1(t) / X2(t-1) - 1. Never X1(t) / X1(t-1)."""
    roll = x1.index.month.isin(MARKETS[code][2]) | (MARKETS[code][2] == ALL)
    r = np.where(roll, x1 / x2.shift(1) - 1, x1 / x1.shift(1) - 1)
    return pd.Series(r, index=x1.index)


def carry(code, x1, x2):
    """(F1 - F2) / F2, annualised. Positive = backwardation, negative = contango."""
    gap = np.array([months_between_f1_f2(code, m) for m in x1.index.month])
    return (x1 / x2 - 1) * 12 / gap


def load_data(start=START):
    ret, car = {}, {}
    for code in MARKETS:
        x1, x2 = load_prices(code, 1), load_prices(code, 2)
        both = pd.concat([x1, x2], axis=1, sort=True).dropna()  # W 1 starts in 2010, W 2 in 1996
        x1, x2 = both.iloc[:, 0], both.iloc[:, 1]
        ret[code], car[code] = rolled_return(code, x1, x2), carry(code, x1, x2)
    ret, car = pd.DataFrame(ret).loc[start:], pd.DataFrame(car).loc[start:]
    ret.iloc[0] = np.nan                                   # first month: no previous price
    return ret, car


def roll_flags(index):
    return pd.DataFrame({c: index.month.isin(MARKETS[c][2]) for c in MARKETS}, index=index)


# ---------------------------------------------------------------- 2. strategy
def weights(signal, ret, sizing="equal"):
    """Weights decided at the end of each month. Long leg sums to +1, short leg to -1."""
    w = pd.DataFrame(0.0, index=signal.index, columns=signal.columns)
    vol = ret.rolling(12, min_periods=6).std()
    for d in signal.index:
        s = signal.loc[d].dropna()
        if len(s) < 3:
            continue
        if sizing == "rank":                              # the paper: weight ~ rank - average rank
            rank = s.rank() - s.rank().mean()
            w.loc[d, s.index] = rank / rank.abs().sum() * 2
            continue
        n = max(1, len(s) // 3)                            # a third of the markets on each side
        longs, shorts = s.nlargest(n).index, s.nsmallest(n).index
        if sizing == "equal":
            w.loc[d, longs], w.loc[d, shorts] = 1 / n, -1 / n
        else:                                              # "inverse_vol": calm markets get more
            iv = 1 / vol.loc[d]
            if iv[longs].isna().any() or iv[shorts].isna().any():
                continue
            w.loc[d, longs] = iv[longs] / iv[longs].sum()
            w.loc[d, shorts] = -iv[shorts] / iv[shorts].sum()
    return w


def run_strategy(ret, car, annualise=True, smooth=1, sizing="equal"):
    """Monthly P&L after costs, and the weights held each month.
    If the last row of ret is empty (next month), its weights are the positions to take now."""
    signal = car if annualise else car * pd.DataFrame(
        {c: [months_between_f1_f2(c, m) / 12 for m in car.index.month] for c in car}, index=car.index)
    signal = signal.rolling(smooth).mean()
    w = weights(signal, ret, sizing)

    held = w.shift(1)                                       # decided at t, held in t+1: no look-ahead
    gross = (held * ret).sum(axis=1, min_count=1)
    cost_bp = pd.Series({c: MARKETS[c][3] for c in MARKETS}) / 10_000
    trading = (held.diff().abs() * cost_bp).sum(axis=1)
    rolling = (held.abs() * roll_flags(ret.index) * 2 * cost_bp).sum(axis=1)
    pnl = (gross - trading - rolling)[held.abs().sum(axis=1) > 0].dropna()
    return pnl, held


# ---------------------------------------------------------------- 3. statistics
def stats(pnl):
    n = len(pnl)
    sr = pnl.mean() / pnl.std() * np.sqrt(12)
    nav = (1 + pnl).cumprod()
    return {
        "Return (ann.)": pnl.mean() * 12,
        "Vol (ann.)": pnl.std() * np.sqrt(12),
        "Sharpe": sr,
        "t-stat": sr * np.sqrt(n / 12),       # = mean / (std / sqrt(n))
        "Max drawdown": (nav / nav.cummax() - 1).min(),
        "Skew": skew(pnl),
        "Months": n,
    }


def deflated_sharpe(pnl, trial_sharpes):
    """Bailey and Lopez de Prado (2014). Probability that the true Sharpe is above zero,
    knowing we tried N versions (trial_sharpes, monthly Sharpes of every trial)."""
    n_trials = len(trial_sharpes)
    sr = pnl.mean() / pnl.std()                                     # monthly Sharpe
    euler = 0.5772
    sr0 = np.std(trial_sharpes, ddof=1) * ((1 - euler) * norm.ppf(1 - 1 / n_trials)
                                           + euler * norm.ppf(1 - 1 / (n_trials * np.e)))
    g3, g4 = skew(pnl), kurtosis(pnl, fisher=False)
    z = (sr - sr0) * np.sqrt(len(pnl) - 1) / np.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    return norm.cdf(z), sr0 * np.sqrt(12)


# ---------------------------------------------------------------- 4. main
if __name__ == "__main__":
    ret, car = load_data()
    ret.to_csv("data/bloomberg/rolled_returns.csv", float_format="%.6f")
    car.to_csv("data/bloomberg/carry_signal.csv", float_format="%.6f")

    # every version I try goes into the trials log, good or bad (full sample: the paper fixed the rule)
    trials = []
    for sizing in ["equal", "inverse_vol", "rank"]:
        for annualise in [True, False]:
            for smooth in [1, 3]:
                p, _ = run_strategy(ret, car, annualise, smooth, sizing)
                s = stats(p)
                trials.append({"sizing": sizing, "annualised_carry": annualise, "carry_average_months": smooth,
                               "sharpe": round(s["Sharpe"], 3), "t_stat": round(s["t-stat"], 2),
                               "monthly_sharpe": p.mean() / p.std()})
    trials = pd.DataFrame(trials)
    trials.drop(columns="monthly_sharpe").to_csv("results/trials_log.csv", index=False)

    # the pre-registered rule: annualised carry, this month only, top/bottom third, equal weights
    pnl, held = run_strategy(ret, car)
    pnl_rep, pnl_oos = pnl.loc[:REPLICATION_END], pnl.loc[REPLICATION_END:]
    dsr, lucky_sr = deflated_sharpe(pnl, trials["monthly_sharpe"])

    table = pd.DataFrame({"2010-2012 (paper period)": stats(pnl_rep), "2013-2026 (out-of-sample)": stats(pnl_oos),
                          "Full": stats(pnl)})
    print(table.round(3))
    print(f"\nTrials: {len(trials)} | Sharpe the best trial would show by luck: {lucky_sr:.2f}"
          f" | Deflated Sharpe (full sample): {dsr:.2f}")
    table.round(3).to_csv("results/summary.csv")
    pd.Series({"n_trials": len(trials), "lucky_sharpe": round(lucky_sr, 3), "dsr_full_sample": round(dsr, 3)}
              ).to_csv("results/dsr.csv", header=False)
    pnl.to_csv("results/monthly_pnl.csv", header=["pnl"], float_format="%.6f")

    # where does the money come from? by commodity and by sector (gross of costs)
    contrib = (held.loc[pnl.index] * ret.loc[pnl.index]).sum() / len(pnl) * 12
    contrib.round(4).to_csv("results/contribution_by_market.csv", header=["return_per_year"])
    sector = contrib.groupby(lambda c: MARKETS[c][1]).sum()
    print("\nReturn per year by sector (gross):\n", sector.round(4))
    share_long = (held.loc[pnl.index] > 0).mean().round(2)
    share_short = (held.loc[pnl.index] < 0).mean().round(2)
    print("\nShare of months long / short:\n", pd.DataFrame({"long": share_long, "short": share_short}))

    by_year = pnl.groupby(pnl.index.year).apply(lambda x: (1 + x).prod() - 1)
    by_year.round(4).to_csv("results/pnl_by_year.csv", header=["return"])

    # is it a known premium? compare with a long-only basket and with momentum on the same 10
    long_only = ret.loc[pnl.index].mean(axis=1)                       # equal weight, always long
    mom_signal = (1 + ret).rolling(12).apply(np.prod, raw=True) - 1  # 12-month return
    mom_pnl, _ = run_strategy(ret, mom_signal)                       # same machine, other signal
    both = pd.concat([pnl, long_only, mom_pnl], axis=1, join="inner").dropna()
    both.columns = ["Carry", "Long-only basket", "Momentum"]
    corr = both.corr().round(2)
    print("\nCorrelations:\n", corr)
    corr.to_csv("results/correlations.csv")

    # zoom on market events
    events = {"Oil crash (Jul14-Jan16)": ("2014-07", "2016-01"), "Covid (Feb-Apr 2020)": ("2020-02", "2020-04"),
              "Inflation 2021-2022": ("2021-01", "2022-12"), "Oil shock 2026 (Feb-Apr)": ("2026-02", "2026-04")}
    rows = []
    for name, (a, b) in events.items():
        rows.append({"Event": name, "Carry book": (1 + pnl.loc[a:b]).prod() - 1,
                     "Long-only basket": (1 + long_only.loc[a:b]).prod() - 1})
    ev = pd.DataFrame(rows).set_index("Event")
    print("\n", ev.round(3))
    ev.round(4).to_csv("results/events.csv")

    # robustness: 1996-2009, only 4 markets have data (WTI, gold, copper, corn): 1 long, 1 short
    ret_old, car_old = load_data("1996-01")
    old_pnl, _ = run_strategy(ret_old.loc[:"2010-01"], car_old.loc[:"2010-01"])
    s_old = stats(old_pnl)
    print(f"\n1996-2009, 4 markets: Sharpe {s_old['Sharpe']:.2f}, t-stat {s_old['t-stat']:.2f}")
    pd.Series(s_old).round(3).to_csv("results/robustness_1996_2009.csv", header=["1996-2009, 4 markets"])

    # ------------------------------------------------------------ charts
    plt.figure(figsize=(10, 5))
    (1 + pnl).cumprod().plot(label="Carry book (long 3 / short 3)", lw=2)
    (1 + long_only).cumprod().plot(label="Long-only basket of the 10", alpha=0.7)
    plt.axvspan(pnl.index[0], pd.Timestamp(REPLICATION_END), color="grey", alpha=0.15, label="Paper period")
    plt.legend(); plt.title("Growth of 1, after costs"); plt.tight_layout()
    plt.savefig("results/1_equity_curve.png", dpi=120); plt.close()

    plt.figure(figsize=(8, 4))
    contrib.rename(lambda c: MARKETS[c][0]).sort_values().plot.barh()
    plt.title("Return per year by commodity (gross)"); plt.tight_layout()
    plt.savefig("results/2_contribution.png", dpi=120); plt.close()

    plt.figure(figsize=(8, 4))
    t = trials.copy()
    t["version"] = t.sizing + np.where(t.annualised_carry, "", " / raw") + np.where(t.carry_average_months == 3, " / 3M avg", "")
    t.set_index("version")["sharpe"].sort_values().plot.barh(
        color=["tab:red" if v == "equal" else "tab:blue" for v in t.sort_values("sharpe").version])
    plt.xlabel("Sharpe 2010-2026"); plt.title("The 12 trials (red = the pre-registered rule)")
    plt.tight_layout(); plt.savefig("results/3_trials.png", dpi=120); plt.close()

    plt.figure(figsize=(9, 4))
    by_year.plot.bar(color=["tab:green" if v > 0 else "tab:red" for v in by_year])
    plt.axhline(0, color="black", lw=0.8); plt.title("Return by year, after costs"); plt.tight_layout()
    plt.savefig("results/4_by_year.png", dpi=120); plt.close()
