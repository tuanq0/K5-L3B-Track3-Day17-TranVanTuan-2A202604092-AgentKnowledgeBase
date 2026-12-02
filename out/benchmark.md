# Benchmark results

25 questions · generator = MODEL_STRONG (`claude-sonnet-5-5`) · judge = same model, judge cost excluded

prices (USD per 1M tokens in / out, as recorded per row): strong 2 / 10 · fast 0.1 / 0.5

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 14% | 0% | 4.88 | 1.0 | 80 / 465 | 0.0048 | 0 |
| flat | 90% | 93% | 2.50 | 1.0 | 1587 / 230 | 0.0055 | 0 |
| agentic | 92% | 92% | 3.96 | 2.2 | 2845 / 383 | 0.0050 | 0 |
| wiki | 68% | 98% | 2.42 | 1.0 | 4266 / 217 | 0.0107 | 0 |
| graph | 44% | 0% | 3.02 | 1.0 | 5376 / 149 | 0.0122 | 0 |
| hybrid | 94% | 92% | 3.30 | 1.0 | 6248 / 225 | 0.0147 | 0 |

## Accuracy by question type

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 0% | 75% | 75% | 50% | 25% | 75% |
| conflict (n=1) | 0% | 50% | 50% | 50% | 50% | 50% |
| cross_component (n=3) | 0% | 100% | 100% | 67% | 50% | 100% |
| multi_hop (n=4) | 12% | 88% | 88% | 50% | 38% | 88% |
| single_hop (n=13) | 15% | 92% | 96% | 73% | 38% | 100% |
| unanswerable (n=2) | 50% | 100% | 100% | 100% | 100% | 100% |

## One-off indexing cost

| index | LLM calls | tokens in / out | LLM time (s) | cost (USD) |
|---|---|---|---|---|
| wiki | 122 | 333560 / 102174 | 549.5 | 0.7535 |
| graph | 102 | 195226 / 103300 | 605.8 | 1.4235 |

## Per-question scores

| id | type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|---|
| q01 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q02 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q03 | single_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.5 | 1.0 |
| q04 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q05 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q06 | multi_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q07 | aggregation | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 |
| q08 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q09 | cross_component | 0.0 | 1.0 | 1.0 | 0.0 | 0.5 | 1.0 |
| q10 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q11 | conflict | 0.0 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 |
| q12 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 0.0 | 1.0 |
| q13 | single_hop | 0.0 | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 |
| q14 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q15 | single_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.5 | 1.0 |
| q16 | single_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.5 | 1.0 |
| q17 | multi_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q18 | multi_hop | 0.0 | 0.5 | 0.5 | 0.0 | 0.0 | 0.5 |
| q19 | single_hop | 0.5 | 1.0 | 1.0 | 0.5 | 0.0 | 1.0 |
| q20 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q21 | aggregation | 0.0 | 1.0 | 1.0 | 0.0 | 0.0 | 1.0 |
| q22 | single_hop | 0.0 | 0.5 | 0.5 | 0.5 | 0.0 | 1.0 |
| q23 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.5 | 1.0 |
| q24 | unanswerable | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q25 | unanswerable | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Prices come from PRICE_* in .env at run time (placeholders unless you set them); indexing cost is priced when the index is built. Latency = max(wall time, recorded LLM time): cache hits replay the original call latency.
