# Results

## Public ladder (December 2026)

100 rated Gen 9 Random Battle games on a dedicated account, against whoever the ladder matched it
with. Default engine, ladder time manager (about 2 s per move when the best move is clear, up to
about 7 s when it is close), 4 sampled worlds, one CPU worker.

| | |
|---|---|
| Record | **73 wins, 27 losses** (73%) |
| 95% confidence interval (Wilson) | 63.6–80.7% |
| Rating | 1000 at the start, **2009** at the end (also its best) |
| Move timeouts / budget overruns | 0 / 0 |
| Thinking time per move | median 2.0 s, mean 3.4 s, max 7.4 s (2,737 searched moves) |

Win rate by the opponent's rating at the time of the game:

| Opponent rating | Games | Wins |
|---|---:|---:|
| under 1300 | 15 | 12 |
| 1300–1499 | 11 | 10 |
| 1500–1699 | 29 | 21 |
| 1700–1899 | 25 | 16 |
| 1900 and above | 13 | 7 |

These are unpaired games against a changing pool of human players and bots, so they show ladder
strength, not a controlled comparison. The client restarted five times during the run because it
exits on an unexpected server popup between games; no game was lost to this.

A later 20-game infrastructure smoke batch went **9–11** (45%, Wilson 95% CI 25.82–65.79%).
All 20 games saved their replays and requests, with no decision timeouts, budget overruns or
choice retries. One post-game popup exited the client, so the **smoke requirement failed** despite
the games being finished. Its saved results and compute allocation were independently verified;
they remain a failed infrastructure cohort. The tested recovery fix does not change playing strength.

## Paired benchmark results

The tables below come from local paired games (same teams and random seed, played twice with sides
swapped; see [technical.md §9](technical.md#9-evaluation-methodology)). 400 paired games unless noted, paired 95% CI.

**Progress against Foul Play (equal compute):**

| Version | Score | 95% CI |
|---|---:|---:|
| First floor, 100 ms | 37.75% | 33.25–42.50% |
| Floor, 10 ms | 43.50% | 39.50–47.75% |
| + Bayes evidence, 500 ms | 42.25% | 37.75–47.00% |
| + Choice lock, 500 ms | 44.00% | 39.25–48.75% |
| + identity / PP history, 500 ms | 47.00% | 42.50–51.50% |
| + conditional evidence, 500 ms | 47.75% | 43.25–52.25% |
| + ability fixes, 500 ms | 52.50% | 48.25–57.00% |
| + Snow fix (default), 500 ms | **51.25%** | 46.75–55.75% |
| default, 1000 ms | **50.25%** | 45.50–54.75% |

Different versions used different seeds, so neighbouring rows are not controlled comparisons.

**Internal comparisons:**

| Comparison | Score | 95% CI |
|---|---:|---:|
| 1 world vs 2 worlds, 10 ms | 57.50% | 53.00–62.00% |
| Choice lock + Bayes vs original floor | 55.75% | 51.50–60.00% |
| identity / PP history vs original floor | 57.00% | 52.50–61.50% |

**Learned and assistance components vs the default:**

| Candidate | Position agreement | Games |
|---|---:|---|
| Default at 500 ms | 75.25% (73.3–77.1%) | — |
| Network alone | 41.2% | rejected at position test |
| Root blend μ = 0.05 | 75.6% | 51.25%, 800 games, 48.75–53.88%, SPRT inconclusive |
| Root blend μ = 0.10 | 75.65% | 50.75%, 800 games, 48.00–53.50%, SPRT inconclusive |
| Root blend μ = 0.20 | 74.25% | rejected at position test |
| Predicted response (pruned tables), λ ∈ {0, 0.25, 0.5} | ~56% | rejected at position test |
| Action-likelihood weighting | — | 44.50% (40.50–48.25%) |
| Python learning search | — | 10.50% (7.75–13.50%) |

**Infrastructure:** 371 automated tests; tracker parity on 31,653 battles; 4,627/10,000 exact
damage positions.

---
