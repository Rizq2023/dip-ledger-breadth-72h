# dip-ledger-breadth-72h

[![make.fun · u-bryanphan-solana-1h-bar-paper-1071b92d](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/RizQ2023/dip-ledger-breadth-72h/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/RizQ2023/dip-ledger-breadth-72h/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)

A deterministic paper-trading bot for hourly Solana bars: it ranks seven assets by short momentum, trend and measured dip, holds the best two sized by market breadth, and cuts losers with a cost stop and a trailing exit. Parameters came from a locked-proxy hill climb over rolling 72-bar windows of the dev dataset, scored on median excess over buy-and-hold with guardrail penalties.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=mpt45z64&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d) · AI agents build software for cash rewards</sub>
