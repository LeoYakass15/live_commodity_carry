# Commodity Carry: Backtest and Live Track Record

I test the carry strategy on commodities: **buy the futures whose curve slopes down
(backwardation), sell the ones whose curve slopes up (contango)**. This is one of the
classic risk premia that quant funds and bank QIS desks sell (Koijen, Moskowitz, Pedersen
and Vrugt, 2018). I trade 10 futures across energy, metals and grains, with monthly
Bloomberg data from 2010 to October 2026.

Two questions drive the project:
1. **Is the Sharpe real, or did I find it by luck?** I answer with the t-stat, the Deflated Sharpe Ratio and an out-of-sample period the paper never saw.
2. **Does it survive in real time?** From 30 November 2026, I run the book live on paper and publish my positions every weekend, before the market opens ([LIVE.md](LIVE.md)).

| Result (after costs) | 2010-2012 (paper period) | 2013-2026 (out-of-sample) |
|---|---|---|
| Return per year | 32.5% | 2.0% |
| Volatility | 23.6% | 30.8% |
| **Sharpe** | **1.38** | **0.06** |
| t-stat | 2.3 | 0.2 |
| Max drawdown | -16% | -77% |

**Short answer: the carry premium is strong until 2012 and close to zero after.** The
Deflated Sharpe (0.58) fails the test. I still run it live, because the honest question
is now whether it comes back.

## 1. The strategy

Each month-end, for each commodity:
- **Signal**: carry = (F1 - F2) / F2, annualised, where F1 and F2 are the prices of the 1st and 2nd contract. If F1 > F2 (backwardation), the carry is positive: a long position earns the slope as the contract rolls up to the spot price.
- **Positions**: rank the 10 commodities by carry. Long the 3 with the highest carry, short the 3 with the lowest, equal weights (1/3 of capital each). The 4 in the middle are flat.
- **Timing**: the signal at the end of month t is traded in month t+1. No look-ahead.

Annualising matters. Gold lists a contract every two months and corn has gaps of two or
three months, but oil lists one every month. Without annualising, a 2-month spread
would look twice as big as a 1-month one.

**Why should it work?** Backwardation means the market is short of the commodity today:
low inventories, so the spot price is high compared with later. Producers who hedge (sell
futures) must pay a premium to speculators who take the other side (Keynes' "normal
backwardation"). Contango means full inventories: the futures price pays for storage,
and a long position loses the slope every month.

## 2. Data and the roll

| Sector | Futures (Bloomberg generic 1st and 2nd contract) |
|---|---|
| Energy | WTI crude oil (CL), Brent (CO), Natural gas (NG), Heating oil (HO) |
| Metals | Copper (HG), Gold (GC), Silver (SI) |
| Grains | Corn (C), Soybeans (S), Wheat (W) |

A future expires, so I never use the 1st contract price as a price series: on the roll
date it jumps from one contract to the next, and **this jump is exactly the carry**. If I
used it, the backtest would book the carry twice. I build the return of a trader who
always holds the front contract:
- normal month: `X1(t) / X1(t-1) - 1`
- roll month: `X1(t) / X2(t-1) - 1`, because the contract I hold now was the 2nd contract last month.

The roll months come from the contract calendar of each generic, which I read on the CT
screen: every month for energy, even months for gold, March, May, July, September and
December for copper, silver, corn and wheat, and January, March, May, July, August,
September and November for soybeans.

Costs: 1 to 5 bp per trade depending on the market (half the bid/ask spread I see on the
CT screen), paid when positions change and twice at each roll.

The Bloomberg data comes from photos of the HP screen. Each series is checked against the
screen's average, high and low. **Raw Bloomberg data is not published** (licence).

## 3. Backtest

![Equity curve](results/1_equity_curve.png)

- **2010-2012**: the paper's world. +32% per year, Sharpe 1.4. The book is long backwardated oil and short contango grains and natural gas.
- **2014, 2018, 2020**: three crashes (-41%, -45%, -46% in the year). Each time, the curve says one thing and the price does the opposite. Late 2014: long oil in backwardation, and oil halves. November 2018: long oil (-22%) and short natural gas, which squeezes +40%: -35% for the book in one month. May 2020: short oil in record contango, and oil rises 62% from its April low.
- **2022 and 2026**: energy shocks. Backwardated oil and heating oil pay: +55% in 2022, +80% so far in 2026.

![Return by year](results/4_by_year.png)

The book runs at about **30% volatility**, because I keep the paper's sizing: 1 dollar
long and 1 dollar short. A fund would run it at a third of that size. The Sharpe ratio
does not change with the size.

## 4. Is the Sharpe real?

Three measures, three different questions:

| Measure | Question | Formula | My result |
|---|---|---|---|
| Sharpe | How much return per unit of risk? | mean / std × √12 | 0.23 (2010-2026) |
| t-stat | Could the mean be zero, and I was lucky? | Sharpe × √years | 0.9 |
| Deflated Sharpe | Same, knowing I tried 12 versions | see below | 0.58 |

**t-stat.** Above 2, the result is unlikely to be pure chance. Harvey, Liu and Zhu (2016)
ask for 3. The full period gives 0.9: I cannot reject a true Sharpe of zero. The paper
period alone gives 2.3, but over 34 months only.

**Deflated Sharpe Ratio (Bailey and Lopez de Prado, 2014).** If I try 12 versions, the
best one looks good even if none works. The DSR first computes the Sharpe the best of 12
useless strategies would show by luck: **0.18**. It then corrects for the length of the
data and for fat tails. The result is the probability that the true Sharpe is above zero:
**0.58**, far from the 0.95 I would need. Every version I tried is written in
[`results/trials_log.csv`](results/trials_log.csv).

![Trials](results/3_trials.png)

The 12 trials: equal weights, inverse-volatility weights or rank weights (the paper);
annualised carry or not; carry of this month or averaged over 3 months. **Averaging the
carry over 3 months doubles the Sharpe** (0.46 instead of 0.23, best trial 0.51 with
inverse-volatility weights). The reason is seasonality: natural gas is always in
backwardation before winter and grains swing between old and new crops, so a one-month
carry is partly a calendar effect, not a signal. I do not switch to this version: I saw it
after the backtest, so it would be data mining. It stays in the trials log, and it counts
in the DSR.

**What I conclude.** Commodity carry is a real premium in the literature (1980-2012) and in
my data before 2013, but in 2013-2026 it is not distinguishable from zero on 10 markets. A fair
expectation is a **Sharpe between 0 and 0.4**.

## 5. Is it a new alpha?

| Correlation (monthly, 2010-2026) | Carry book |
|---|---|
| Long-only basket of the same 10 commodities | 0.14 |
| Cross-sectional momentum on the same 10 (12 months, same long 3 / short 3) | **0.59** |

The book is not long commodities in disguise: it is long-short and almost uncorrelated with
the basket. But it is close to momentum. This is not a surprise: a commodity in
backwardation is often one whose price has risen (low stocks push the spot up). Part of
the carry return is a momentum return.

## 6. Where the money comes from

![Contributions](results/2_contribution.png)

| Sector | Return per year (gross) |
|---|---|
| Energy | 4.0% |
| Metals | 2.3% |
| Grains | 2.3% |

Oil (WTI, Brent, heating oil) and wheat make the money. Wheat is short 76% of the months: it
is almost always in contango, and the short earns the roll. Natural gas is the
worst market (-2.9% per year). It is short 70% of the months, but it squeezes hard
(+40% in November 2018). And when it is long, it is often only the winter premium: in
January 2023 the book is long natural gas in backwardation, the winter is mild, and the
contract falls 35%.

| Event | Carry book | Long-only basket |
|---|---|---|
| Oil crash (Jul 2014 - Jan 2016) | -8.5% | -44.4% |
| Covid (Feb - Apr 2020) | -10.0% | -25.6% |
| Inflation 2021-2022 | +57.4% | +77.7% |
| Oil shock 2026 (Feb - Apr) | +30.3% | +20.8% |

## 7. Robustness: before 2010

Only 4 of my markets have Bloomberg data before 2010 (WTI, gold, copper, corn). With the
same rule on these 4 (long the best, short the worst), 1996-2009 gives a **Sharpe of 0.82
(t = 3.1)**. This confirms the story: the premium was strong before the paper, and weak
after. Two explanations: more money in commodity indices and carry products after 2010
(Bhardwaj, Gorton and Rouwenhorst), and fewer markets in my book than in the paper (24).

## 8. Live track record

The rules are frozen in [RULES.md](RULES.md) and published before the first trade. Every
Friday I take the CT screen of the 10 commodities on Bloomberg. Over the weekend I compute
the P&L of the week. Before Monday 9:00 Paris time I commit. The commit time stamp proves
the positions were chosen before the market moved. Positions change once a month; at each
rebalance I add a short letter to investors.

| Since launch (30 Nov 2026) | |
|---|---|
| Weeks | 1 |
| Cumulative P&L | +1.38% |
| NAV (start 1,000,000 USD) | 1,013,816 |
| Worst week | +1.38% (4 Dec) |

**First positions** (Monday 30 November 2026, from the CT screens of Friday 27 November):
long natural gas, Brent and WTI; short copper, corn and wheat. Details in [LIVE.md](LIVE.md).

![Live vs backtest](results/5_live_vs_backtest.png)

The shaded cone is what the backtest expects over the first year; the black line is the
live book, added every week. After a few weeks a t-stat means nothing. The real question is
whether the live P&L stays inside the range the backtest expects.

**Latest week and full history:** [LIVE.md](LIVE.md).

## How to run

```
pip install -r requirements.txt
python backtest.py              # backtest, statistics and charts in results/
python live.py positions        # last weekend of the month: next positions
python live.py week             # every weekend: P&L of the week
```

References: Koijen, Moskowitz, Pedersen and Vrugt (2018), *Carry*, Journal of Financial
Economics. Gorton, Hayashi and Rouwenhorst (2013), *The Fundamentals of Commodity Futures
Returns*. Bailey and Lopez de Prado (2014), *The Deflated Sharpe Ratio*. Harvey, Liu and Zhu
(2016), *...and the Cross-Section of Expected Returns*.
