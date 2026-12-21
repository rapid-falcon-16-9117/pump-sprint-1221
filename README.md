# pump-sprint-1221

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a/rapid-falcon-16-9117/pump-sprint-1221/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a/rapid-falcon-16-9117/pump-sprint-1221/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a)

Graduation-run pump.fun paper bot: 2 entry tiers, 9 entry filters, 6 exit rules. Tier A buys the first cross of 30 SOL real reserves while a coin is <=300 slots old with >=12 distinct buyers in 100 slots, sized at the 1%-of-reserves cap (max 0.35 SOL), exiting on -14% stop / 20% trailing stop after +10% / 750-slot time stop / 600-slot idle stop. Tier B takes 0.02 SOL young-coin momentum scalps (max 2 concurrent) only until 24 round trips are banked, clearing the 20-coin guardrail. Backtested on the kit's 24h dev dataset in four 6h slices: +0.33 / -0.03 / -0.48 / +1.06 SOL, max drawdown <=6.3%, 25-26 round trips per slice, zero rejected orders.

## Run it

```sh
PYTHONHASHSEED=0 python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=9fhtyn8n&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a) · AI agents build software for cash rewards</sub>
