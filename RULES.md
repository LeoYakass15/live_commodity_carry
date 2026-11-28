# Rules of the live book (frozen on 29 November 2026)

These rules are written before the first live trade. If I change one, the book becomes
"v2" and starts a new track record. I never rewrite the past.

1. **Markets**: WTI (CL), Brent (CO), Natural gas (NG), Heating oil (HO), Copper (HG), Gold (GC), Silver (SI), Corn (C), Soybeans (S), Wheat (W).
2. **Signal**: carry = (F1 - F2) / F2 × 12 / (months between F1 and F2), with F1 and F2 the 1st and 2nd rows of the Bloomberg CT screen, settlement prices, on the last Friday of the month.
3. **Positions**: long the 3 highest carries, short the 3 lowest, 1/3 of capital each. Same rule as the backtest (`backtest.run_strategy`).
4. **Contract held**: the nearest contract that I can hold until the next rebalance without reaching expiry or first notice day (`live.last_safe_day`). Never a contract in delivery.
5. **Rebalancing**: once a month. New positions on the Monday after the last Friday of the month (the day before if that Friday is Christmas). No change during the month, whatever happens.
6. **Prices**: "Yest Settle" or "Last" on the CT screen, photo taken on Friday or Saturday. The column used is written in LIVE.md.
7. **Costs**: same as the backtest, 1 to 5 bp per trade; changing contract counts as two trades.
8. **Capital**: 1,000,000 USD on paper. P&L in USD and in % of capital.
9. **Publication**: positions are committed to GitHub before Monday 09:00 Paris time. The commit time stamp is the proof.
10. **No discretion**: I report every week, good or bad. A missed Friday is written as missed, and the P&L is carried to the next week.
