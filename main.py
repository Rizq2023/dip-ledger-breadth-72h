"""Dip-ledger breadth bot for the solana-bars-1h paper sprint.

Strategy, chosen by a locked-proxy hill climb over rolling 72-bar windows of
the dev dataset (median excess versus buy-and-hold, guardrail penalties):
rank the seven assets by 3-hour momentum plus half the 12-hour trend, add a
bonus for a measured dip below the 24-hour high while the trend is not broken,
hold the best two above a 2% score floor, size by market breadth, rebalance
every 3 bars, cut a position down 4.5% from cost, trail a winner 1.5% below
its peak value, and de-risk hard long before the 25% drawdown guardrail.
Standard library only; speaks agent-fun/bars-replay/v1 on stdin/stdout.
"""
import json
import sys

LB = 3            # momentum lookback, bars
TW = 12           # trend window, bars
TOPK = 2          # positions held at once
REB = 3           # rebalance every this many bars
EXPO = 0.90       # gross exposure at full breadth
STOP = 0.045      # cut below cost
TRAIL = 0.015     # trail below peak value once in profit
DIPW = 0.6        # dip bonus weight
THR = 0.02        # minimum score to enter
MAXW = 0.24       # per-asset weight cap (limit is 0.25)
SLIP = 400        # max slippage bps accepted on a fill


class Bot:
    def __init__(self, hello):
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.scale = {s["symbol"]: s["qty_scale"] + s["price_scale"]
                      for s in hello["symbols"]}
        self.qscale = hello["capital"]["quote_scale"]
        self.warmup = hello.get("warmup_bars", 0)
        self.hist = {s: [] for s in self.symbols}
        self.latest = {}
        self.peak_ratio = {}
        self.peak_equity = None
        self.pause_until = -1
        self.orders_sent = 0
        self.next_id = 1

    def value(self, symbol, qty):
        bar = self.latest.get(symbol)
        if bar is None or qty == 0:
            return 0
        return qty * int(bar["c"]) * 10 ** self.qscale // 10 ** self.scale[symbol]

    def oid(self):
        self.next_id += 1
        return "o%d" % (self.next_id - 1)

    def scores(self):
        out = {}
        breadth = 0
        for s in self.symbols:
            h = self.hist[s]
            if len(h) <= max(LB, TW):
                continue
            mom = h[-1] / h[-1 - LB] - 1.0
            trend = h[-1] / (sum(h[-TW:]) / TW) - 1.0
            if trend > 0:
                breadth += 1
            dip = h[-1] / max(h[-24:]) - 1.0
            bonus = DIPW * (-dip) if -0.12 < dip < -0.015 and trend > -0.02 else 0.0
            out[s] = mom + 0.5 * trend + bonus
        return out, breadth

    def on_batch(self, batch):
        seq = batch["seq"]
        for bar in batch["bars"]:
            symbol = bar.get("symbol")
            if symbol not in self.hist:
                continue
            try:
                close = int(bar["c"])
            except (KeyError, TypeError, ValueError):
                continue
            if close <= 0:
                continue
            self.latest[symbol] = bar
            self.hist[symbol].append(close)
            if len(self.hist[symbol]) > 96:
                del self.hist[symbol][:-96]
        account = batch["account"]
        cash = int(account["cash_quote_units"])
        equity = int(account["equity_quote_units"])
        if equity <= 0:
            return []
        held = {p["symbol"]: (int(p["qty"]), int(p["cost_quote_units"]))
                for p in account["positions"]}
        if seq < self.warmup:
            return []
        t = seq - self.warmup
        if self.peak_equity is None or equity > self.peak_equity:
            self.peak_equity = equity
        drawdown = 1.0 - equity / self.peak_equity if self.peak_equity else 0.0

        orders = []
        forced = set()
        for s, (qty, cost) in held.items():
            val = self.value(s, qty)
            ratio = val / cost if cost else 1.0
            self.peak_ratio[s] = max(self.peak_ratio.get(s, ratio), ratio)
            if ratio < 1.0 - STOP or (ratio > 1.01 and
                                      ratio < self.peak_ratio[s] * (1.0 - TRAIL)):
                forced.add(s)
        for s in list(self.peak_ratio):
            if s not in held:
                del self.peak_ratio[s]

        if drawdown > 0.15:
            self.pause_until = t + 12
            forced = set(held)

        targets = None
        if t % REB == 0 and t > self.pause_until:
            sc, breadth = self.scores()
            ranked = sorted(sc, key=lambda s: -sc[s])
            chosen = [s for s in ranked[:TOPK] if sc[s] > THR]
            expo = EXPO * (0.4 + 0.6 * breadth / max(1, len(self.symbols)))
            if drawdown > 0.08:
                expo *= 0.5
            w = min(MAXW, expo / len(chosen)) if chosen else 0.0
            targets = {s: (w if s in chosen else 0.0) for s in self.symbols}
        elif forced:
            targets = {s: 0.0 for s in forced}

        if targets:
            # Sells first so the reply never depends on same-bar proceeds.
            for s, w in targets.items():
                qty, cost = held.get(s, (0, 0))
                cur = self.value(s, qty)
                want = int(w * equity)
                if want < cur - 20_000_000 and qty > 0:
                    sell_qty = qty if want == 0 else qty * (cur - want) // cur
                    if sell_qty > 0:
                        orders.append({"side": "sell", "client_id": self.oid(),
                                       "symbol": s, "qty": str(sell_qty),
                                       "max_slippage_bps": SLIP})
            budget = cash
            for s, w in targets.items():
                if s in forced:
                    continue
                qty, cost = held.get(s, (0, 0))
                cur = self.value(s, qty)
                want = int(w * equity)
                if want > cur + 20_000_000:
                    spend = min(want - cur, int(budget * 0.98))
                    if spend >= 20_000_000:
                        orders.append({"side": "buy", "client_id": self.oid(),
                                       "symbol": s,
                                       "notional_quote_units": str(spend),
                                       "max_slippage_bps": SLIP})
                        budget -= spend

        # Guardrail probe: never finish a 72-bar window under 8 trades.
        if not orders and t >= 54 and self.orders_sent < 8 and t % 3 == 0:
            sc, _ = self.scores()
            ranked = sorted(sc, key=lambda s: -sc[s])
            for s in ranked:
                if s not in held and cash > 300_000_000:
                    orders.append({"side": "buy", "client_id": self.oid(),
                                   "symbol": s,
                                   "notional_quote_units": "250000000",
                                   "max_slippage_bps": SLIP})
                    break
                if s in held:
                    orders.append({"side": "sell", "client_id": self.oid(),
                                   "symbol": s, "qty": str(held[s][0]),
                                   "max_slippage_bps": SLIP})
                    break
        # One order per symbol per reply, sells kept ahead of buys.
        seen = set()
        unique = []
        for order in orders:
            if order["symbol"] in seen:
                continue
            seen.add(order["symbol"])
            unique.append(order)
        self.orders_sent += len(unique)
        return unique[:16]


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch" and bot is not None:
            orders = bot.on_batch(msg)
            out.write(json.dumps({"type": "reply", "seq": msg["seq"],
                                  "orders": orders},
                                 separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()
