# Data and methodology notes

Crypto Vision must separate facts, calculations, predictions, and explanations. Connected market values require a successful provider response and a freshness timestamp. An unavailable provider produces an unavailable-data state; it must never be replaced with fabricated live values.

Portfolio calculations use transactions as the source of truth. The foundation module implements FIFO lots, includes buy fees in unit cost, subtracts sell fees from realized P&L, supports partial sales, and rejects sales that exceed available lots. The connected service should document transfer semantics and preserve audit history for corrections.

Risk, optimization, prediction, Monte Carlo, and backtesting outputs must disclose the historical window, assumptions, model version, training timestamp, and limitations. Historical or simulated results are not guarantees of future results.
