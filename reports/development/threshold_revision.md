# Development threshold revision

Revised November 9, 2026 after reviewing development results. The original run, configuration and source are preserved in reports/development_initial/. The split and all 68 saved prediction/score files are unchanged; only threshold selection differs. Test performance remains unevaluated.

For series with development events, selection now maximizes detected windows within the false-episode budget. Ties prefer fewer false episodes, fewer flagged readings and a higher threshold. For series without events, retain the closest false rate below budget, then fewer flagged readings and a higher threshold. The 90th-percentile candidate restriction and 10% alert-occupancy limit are unchanged.

This change was motivated by the first rule preferring no alerts over useful zero-false-alert detections. It uses development labels more directly and therefore increases selection optimism. It is not independent evidence that the models improved.

| Method | Budget/day | Previous detected | Revised detected | Previous false/day | Revised false/day |
|---|---:|---:|---:|---:|---:|
| rolling_12 | 0.1 | 0/13 | 6/13 | 0.000 | 0.000 |
| rolling_12 | 0.5 | 6/13 | 7/13 | 0.354 | 0.142 |
| rolling_12 | 1.0 | 8/13 | 9/13 | 0.883 | 0.379 |
| persistence | 0.1 | 0/13 | 8/13 | 0.000 | 0.000 |
| persistence | 0.5 | 8/13 | 12/13 | 0.354 | 0.211 |
| persistence | 1.0 | 13/13 | 13/13 | 0.883 | 0.428 |
| random_forest | 0.1 | 0/13 | 9/13 | 0.000 | 0.000 |
| random_forest | 0.5 | 9/13 | 13/13 | 0.354 | 0.201 |
| random_forest | 1.0 | 13/13 | 13/13 | 0.883 | 0.386 |
| rolling_6 | 0.1 | 0/13 | 6/13 | 0.000 | 0.000 |
| rolling_6 | 0.5 | 6/13 | 6/13 | 0.333 | 0.110 |
| rolling_6 | 1.0 | 6/13 | 8/13 | 0.862 | 0.347 |

## Paired detection timing

Pair only windows detected by both methods at the same budget. Include a pair in timing summaries only when the series-specific achieved false rates differ by at most 0.05 episodes/day. This tolerance was fixed before the revised run; mismatches remain visible in paired_timing.csv. First-alert differences use the same window, so no assumption about actual incident onset is needed.
Negative B-minus-A values mean method B alerted earlier. The macro mean first averages windows within each series, then averages series equally. Timing remains conditional on common detections and cannot replace missed-window counts.

| Budget | A | B | Common windows | Comparable windows | Series | Macro B minus A minutes |
|---|---|---|---:|---:|---:|---:|
| 0.1 | rolling_12 | persistence | 5 | 5 | 5 | -36.0 |
| 0.1 | rolling_12 | random_forest | 6 | 6 | 6 | -33.3 |
| 0.1 | persistence | random_forest | 7 | 7 | 7 | -3.6 |
| 0.5 | rolling_12 | persistence | 7 | 6 | 6 | -134.2 |
| 0.5 | rolling_12 | random_forest | 7 | 6 | 6 | -33.3 |
| 0.5 | persistence | random_forest | 12 | 9 | 8 | -3.4 |
| 1.0 | rolling_12 | persistence | 9 | 6 | 6 | -134.2 |
| 1.0 | rolling_12 | random_forest | 9 | 6 | 6 | -33.3 |
| 1.0 | persistence | random_forest | 13 | 9 | 8 | -3.4 |

Do not rank detectors from detection counts alone when achieved false rates differ. These comparisons describe development-selected operating points; a final held-out assessment is still required.
