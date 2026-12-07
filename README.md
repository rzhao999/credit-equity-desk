# Agent signal desk

Interactive dashboard for an LLM-agent research desk that writes, tests, and critiques trading signals under code-enforced look-ahead and multiple-testing checks.

**[Open the live dashboard →](https://rzhao999.github.io/credit-equity-desk/)**

[![Agent signal desk dashboard preview](preview.png)](https://rzhao999.github.io/credit-equity-desk/)

## What this shows

Language-model agents propose signals as short Python functions or strategy specs; deterministic code scores every candidate (no peeking at later prices, transaction costs deducted, multiple-testing luck checks applied) before any held-back or sealed years are opened.

Across four searches on the page (**51 signals tested**):

| Search | Signals tried | Agent's pick | t-stat (seen) | t-stat (sealed) | API cost |
|---|---:|---|---:|---:|---:|
| 478 US stocks, prices and company accounts | 20 | Cash ratio, held 5D | 1.32 | 1.61 | $0.21 |
| 478 US stocks, prices only | 18 | Amihud illiquidity, held 21D | 2.24 | -0.24 | $0.20 |
| US credit vs. US equity (run 1) | 6 | Level gap in equity downtrends | 2.73 | 0.53 | $0.47 |
| US credit vs. US equity (run 2) | 7 | None (desk declined) | – | – | $0.59 |

None of the picks held up on sealed data, and the agents flagged that themselves rather than rationalising a false positive.

## Views in the dashboard

| Tab | What you can inspect |
|---|---|
| [Signal search](https://rzhao999.github.io/credit-equity-desk/#search) | Four-search scoreboard, seen-vs-sealed t-stat scatter plot, clickable signal code, sealed quintile returns, and the agent's full report |
| [Credit vs equity](https://rzhao999.github.io/credit-equity-desk/#overview) | Rolling z-score and level-gap readings, forward-return predictability (1 to 63 days), and 1996–2026 strategy growth curves |
| [Regimes](https://rzhao999.github.io/credit-equity-desk/#regimes) | Sixteen pre-specified regime rules tested against a multiple-testing luck bar and a signal-lean control |
| [The agents' analysis](https://rzhao999.github.io/credit-equity-desk/#versions) | Every variant proposed by the researcher agent, objections from the devil's advocate, trade blotters, and P&L by regime |
| [Checks and limits](https://rzhao999.github.io/credit-equity-desk/#more) | Parameter sensitivity grid, known-answer trials on synthetic data (with and without enforced luck gates), and method caveats |

## Notes

- **Auto-updated live ETF signals:** a weekday GitHub Action ([`update-live.yml`](.github/workflows/update-live.yml)) pulls latest closes from Yahoo Finance (`LQD`, `HYG`, `IEF`, `SPY`, `^TNX`, `^VIX`) into `live.json` so the **Signal now** view shows current traded-ETF z-scores automatically.
- **Self-contained static page:** `index.html` embeds only summary statistics, agent code, and agent text—no raw price tables, no external fonts or scripts, and no tracking.
- **Private codebase:** the full multi-agent harness, evaluation code, and data pipelines live in a private repository; this repository publishes the interactive viewer.
- **Research prototype:** not investment advice.
