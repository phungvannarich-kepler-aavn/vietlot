# Power 6/55 Lottery Analyzer

A pure statistical analyzer for Vietnam's Power 6/55 lottery. Fetches historical draw data and generates 5 recommended number sets using different analytical strategies. No LLM or external AI required.

## Quick Start

```bash
python power655_analyzer.py
```

No dependencies beyond Python 3.7+ standard library.

## How It Works

The analyzer fetches historical draw data from [vietlott-data](https://github.com/vietvudanh/vietlott-data) and scores every number (1–55) across five signals:

| Signal | Description |
|--------|-------------|
| **Hot 30d / 60d** | Frequency of appearance in the last 30 or 60 days |
| **Trending** | Whether a number's recent rate is rising vs. its prior period |
| **Overdue** | Days since a number last appeared |
| **All-time** | Historical frequency across all draws |
| **Pairs** | Co-occurrence of number pairs filtered by z-score ≥ 2 |

Five strategies combine these signals with different weights:

1. **Hot + Trending + Pairs** — Recent hot numbers with rising momentum and co-occurrence
2. **Multi-Period Hot** — High frequency across 30d, 60d, and all-time
3. **Hot + Cold Mix** — Blend of hot recent and overdue numbers
4. **Overdue + Trending** — Overdue numbers showing signs of return
5. **Balanced All-Signals** — Equal weight across all signals

Each generated set is also checked for:
- **Range coverage** — spread across five equal ranges (1–11, 12–22, 23–33, 34–44, 45–55)
- **Odd/even balance** — ideally 3:3
- **Sum proximity** — near the expected average of ~168

## Output

The script prints:
- Latest draw result
- Top 10 hot numbers (last 30 days)
- Top 10 overdue numbers
- 5 recommended number sets with metadata
- Rolling backtest results comparing each strategy against a random baseline

## Rolling Backtest

A built-in backtest replays the last 100 draws: for each draw, it uses only prior history to generate picks, then counts how many matched the actual result. Results are compared against a random baseline (expected ~0.655 hits per draw).

## Disclaimer

**Lottery draws are independent random events.** Past results do not influence future outcomes. This tool optimizes for statistical coverage and diversity, not prediction. The backtest consistently shows strategy performance near the random baseline. No method can guarantee a win.

## Data Source

Historical draw data is sourced from [vietvudanh/vietlott-data](https://github.com/vietvudanh/vietlott-data) on GitHub.
