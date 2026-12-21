"""Pump.fun 6H paper sprint bot: graduation-run entries, small filler trades.

What the dev-window data says (24 h sampled replay shipped in the kit):
almost every naive entry loses ~4% a trade after the 125 bps/side fees --
fresh-coin momentum, dip bounces and capitulation buys all decay. The one
bucket that is roughly breakeven-to-positive is the graduation run: the
first time a curve's real SOL reserves cross ~30 SOL (of the ~85 SOL that
completes the curve), the remaining path to completion carries enough
upside tail to pay the fees. So the bot concentrates size there:

  Tier A (main): first cross of 30 SOL real reserves while the coin is
  still young (<= 300 slots old -- old-coin crosses decay, young crosses
  averaged +7% a trade in the dev window), reserves still rising and at
  least 12 distinct buyers in the last 100 slots -> buy at the harness cap
  (1% of real reserves, capped 0.35 SOL). Pyramiding into strength tested
  negative and is disabled. Exits: -14% hard stop, 20% trailing stop once
  +10% is seen, 750-slot time stop, 600-slot inactivity stop, flatten.

  Tier B (guardrail filler): the minimum bar needs round trips >= 0.01 SOL
  on >= 20 coins, so until 24 are banked/projected the bot also takes
  0.02 SOL young-coin momentum scalps (max 2 concurrent, never blocking
  Tier A slots) with tight exits (-10% stop, +15% take-profit, 750-slot
  time stop). Expected cost is a few hundredths of a SOL; it buys the
  right to have Tier A count.

Deterministic: no clock, no randomness, sorted iteration, one entry per
coin per tier, wide slippage (rejected orders still burn fees).
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- Tier A: graduation run --------------------------------------------------
A_CROSS_RQ = 30 * SOL       # first cross of 30 SOL real reserves
A_MAX_RQ = 82 * SOL         # too close to completion: no room left
A_MOM_MIN = 1.02            # reserves still rising over the lookback
A_STAKE_CAP = 35 * SOL // 100
A_MAX_AGE = 300             # cross must happen young: old-coin crosses decay
A_MIN_BUYERS = 12            # distinct buyers in the lookback window
A_ADD1_RQ = 10**15  # pyramiding tested negative: disabled        # pyramid levels (price must confirm)
A_ADD2_RQ = 10**15
A_ADD_CONFIRM = 1.12        # price >= entry * 1.12 to add
A_STOP = 0.86
A_TRAIL_ARM = 1.10
A_TRAIL_GAP = 0.80
A_TIME_STOP = 750
A_IDLE_STOP = 600

# --- Tier B: guardrail filler scalps -----------------------------------------
B_MIN_RQ = 2 * SOL
B_MAX_RQ = 12 * SOL
B_MAX_AGE = 1500
B_MOM_MIN = 1.25
B_DOMINANCE = 1.8
B_MIN_TRADES = 8
B_STAKE = 2 * SOL // 100    # 0.02 SOL
B_MAX_CONCURRENT = 2
B_STOP = 0.90
B_TAKE_PROFIT = 1.15
B_TRAIL_ARM = 1.08
B_TRAIL_GAP = 0.90
B_TIME_STOP = 750
B_IDLE_STOP = 300

MOM_WINDOW = 100            # slots (~40 s) lookback for momentum/flow
SLIPPAGE_BPS = 3000
FLATTEN_AFTER = 52_500      # slots from first batch (~5.8 h)
TARGET_ROUND_TRIPS = 24     # guardrail is 20; keep a margin


class Coin:
    __slots__ = ("created", "hist", "trades", "last_trade_slot", "tier",
                 "entry_price", "entry_slot", "peak_price", "adds",
                 "pending_buy", "pending_sell", "exit_sent", "seen_rq")

    def __init__(self, slot):
        self.created = slot
        self.hist = deque()
        self.trades = deque()
        self.last_trade_slot = slot
        self.tier = None
        self.entry_price = 0.0
        self.entry_slot = 0
        self.peak_price = 0.0
        self.adds = 0
        self.pending_buy = False
        self.pending_sell = False
        self.exit_sent = False
        self.seen_rq = 0


coins = {}
first_slot = None
round_trips = 0
bought_mints = set()
counted_mints = set()


def price(curve):
    if curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def prune(coin, slot):
    while coin.hist and coin.hist[0][0] < slot - MOM_WINDOW:
        coin.hist.popleft()
    while coin.trades and coin.trades[0][0] < slot - MOM_WINDOW:
        coin.trades.popleft()


def on_batch(state, batch):
    global first_slot, round_trips
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    elapsed = slot - first_slot
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    orders = []

    touched = []
    for e in batch["events"]:
        mint = e["mint"]
        coin = coins.get(mint)
        if coin is None:
            coin = coins[mint] = Coin(e.get("slot", slot))
        if e["event"] == "CreateEvent":
            coin.created = e.get("slot", slot)
        elif e["event"] == "TradeEvent":
            coin.last_trade_slot = e.get("slot", slot)
            rq = int(e.get("real_quote_reserves") or 0)
            coin.hist.append((coin.last_trade_slot, rq))
            coin.seen_rq = max(coin.seen_rq, rq)
            is_buy = e.get("is_buy")
            if is_buy is None:
                prev = coin.hist[-2][1] if len(coin.hist) > 1 else rq
                is_buy = rq >= prev
            coin.trades.append((coin.last_trade_slot, bool(is_buy),
                                int(e.get("sol_amount") or 0),
                                e.get("user") or ""))
            touched.append(mint)

    for f in batch["fills"]:
        coin = coins.get(f["mint"])
        if coin is None:
            continue
        if f["side"] == "buy":
            coin.pending_buy = False
            if f["status"] == "filled":
                bought_mints.add(f["mint"])
        else:
            coin.pending_sell = False
            if (f["status"] == "filled" and f["mint"] in bought_mints
                    and f["mint"] not in state.positions
                    and f["mint"] not in counted_mints):
                counted_mints.add(f["mint"])
                round_trips += 1

    free = state.free_cash_lamports()
    slots_open = caps["max_open_positions"] - state.committed_position_count()
    max_orders = caps["max_orders_per_batch"]

    # --- exits + Tier A pyramids ---------------------------------------------
    for mint in sorted(state.positions):
        coin = coins.get(mint)
        curve = state.curves.get(mint)
        if coin is None or curve is None or curve.complete:
            continue
        p = price(curve)
        if p <= 0 or coin.entry_price <= 0:
            continue
        coin.peak_price = max(coin.peak_price, p)
        ratio = p / coin.entry_price
        held = state.positions[mint].token_amount
        if coin.tier == "A":
            stop, arm, gap = A_STOP, A_TRAIL_ARM, A_TRAIL_GAP
            tstop, idle, tp = A_TIME_STOP, A_IDLE_STOP, None
        else:
            stop, arm, gap = B_STOP, B_TRAIL_ARM, B_TRAIL_GAP
            tstop, idle, tp = B_TIME_STOP, B_IDLE_STOP, B_TAKE_PROFIT
        sell_all = (
            elapsed >= FLATTEN_AFTER
            or ratio <= stop
            or (tp is not None and ratio >= tp)
            or (coin.peak_price >= coin.entry_price * arm
                and p <= coin.peak_price * gap)
            or slot - coin.entry_slot >= tstop
            or slot - coin.last_trade_slot >= idle
        )
        if sell_all and not coin.pending_sell and not coin.exit_sent:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": held,
                           "max_slippage_bps": SLIPPAGE_BPS})
            coin.pending_sell = True
            coin.exit_sent = True
        elif (coin.tier == "A" and not coin.pending_buy
              and elapsed < FLATTEN_AFTER and ratio >= A_ADD_CONFIRM):
            level = (A_ADD1_RQ if coin.adds == 0
                     else A_ADD2_RQ if coin.adds == 1 else None)
            if level is not None and curve.real_quote_reserves >= level:
                stake = min(state.max_buy_lamports(mint), A_STAKE_CAP)
                if stake >= B_STAKE and free >= stake + tx:
                    orders.append({"side": "buy", "mint": mint,
                                   "quote_lamports": stake,
                                   "max_slippage_bps": SLIPPAGE_BPS})
                    coin.pending_buy = True
                    coin.adds += 1
                    free -= stake + tx
        if len(orders) >= max_orders:
            return orders

    if elapsed >= FLATTEN_AFTER or slots_open <= 0:
        return orders

    # --- entries ---------------------------------------------------------------
    b_open = sum(1 for m in state.positions
                 if coins.get(m) is not None and coins[m].tier == "B")
    need_b = round_trips + len(state.positions) < TARGET_ROUND_TRIPS
    seen = set()
    for mint in touched:
        if mint in seen or slots_open <= 0 or len(orders) >= max_orders:
            continue
        seen.add(mint)
        coin = coins[mint]
        if coin.tier is not None or coin.pending_buy or mint in state.positions:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        rq = curve.real_quote_reserves
        prune(coin, slot)
        base_rq = coin.hist[0][1] if coin.hist else 0
        mom = rq / base_rq if base_rq > 0 else 0.0

        tier = stake = None
        buyers = {t[3] for t in coin.trades if t[1] and t[3]}
        if (A_CROSS_RQ <= rq <= A_MAX_RQ and mom >= A_MOM_MIN
                and slot - coin.created <= A_MAX_AGE
                and (not buyers or len(buyers) >= A_MIN_BUYERS)):
            tier = "A"
            stake = min(state.max_buy_lamports(mint), A_STAKE_CAP)
        elif (need_b and b_open < B_MAX_CONCURRENT
              and B_MIN_RQ <= rq <= B_MAX_RQ
              and slot - coin.created <= B_MAX_AGE
              and mom >= B_MOM_MIN and len(coin.trades) >= B_MIN_TRADES):
            buy_sol = sum(t[2] for t in coin.trades if t[1])
            sell_sol = sum(t[2] for t in coin.trades if not t[1])
            if buy_sol >= sell_sol * B_DOMINANCE:
                tier = "B"
                stake = min(state.max_buy_lamports(mint), B_STAKE)
        if tier is None or stake is None or stake < B_STAKE \
                or free < stake + tx:
            continue
        orders.append({"side": "buy", "mint": mint,
                       "quote_lamports": stake,
                       "max_slippage_bps": SLIPPAGE_BPS})
        coin.tier = tier
        coin.pending_buy = True
        coin.entry_price = price(curve)
        coin.entry_slot = slot
        coin.peak_price = coin.entry_price
        free -= stake + tx
        slots_open -= 1
        if tier == "B":
            b_open += 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
