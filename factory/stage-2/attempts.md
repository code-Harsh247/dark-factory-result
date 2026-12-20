# Stage 2 planner attempts (R19)

Measuring code: `world_2.py` (`make_quarter`, `World`, `audit`) and `held.py` (`quarter_score`), which the
challenge supplies. The local tool is `stage-2/tools/simulate.py`. It plays each quarter in process twice: once
under the starting policy as stage 2 extends it (`planner.baseline`, R18) and once under the candidate
policy. It reports `100 * (start - loss) / start`, floored at 0, as `held.py` does. All runs use the default
quarter size (200 deployments, 60 packages, 400 advisories, 90 days, world_2's halved slots). Development
seeds are 1–40 and held-out seeds are 41–60. Logs are in `.work/builder-logs/s2/` (`a1-pool40.txt`,
`v-*.txt`, `final-*.txt`).

What the diagnostics showed (`.work/builder-logs/s2/diag.py`, seed 3):
- Every slot is used on every day, even with proactive upgrades off, so slots bind.
- 57% of the loss is on `plain` packages, which cannot share a slot.
- 65% of the loss is on deployments outside their window that day.
- 17% is on exposures that no released version closes yet.

So the main lever is how options are ranked per slot.

| # | Attempt | Mean score, seeds 1–40 | Verdict |
|---|---|---|---|
| 1 | **Pooled greedy** ("pool"). Each (deployment, package, version) gets stage 1's value: the weight removed over 7 days, divided by the horizon, × wait^0.25, where wait now counts freezes. Each option takes one slot: a plain upgrade, or a (package, version) group carrying every deployment it improves. A lazy heap picks options by marginal value per slot. Then come the slot-counting rule-4 fill, proactive upgrades for spare slots, and free joins into open groups. | **61.19** | Kept as the base. |
| 2 | Parameter sweep of attempt 1: no free joins / no proactive / freeze wait cap 14 / alpha 0 / alpha 0.5 | 61.17 / 60.88 / 61.19 / 60.65 / 60.80 | Weak ideas, not bugs. With slots binding, proactive and free joins barely matter. alpha 0.25 stays best. |
| 3 | Exploitation hazard: an unflagged advisory's expected ×10 factor, from the world's draw (likelihood ‰, first exploit about 10 days after publication), × h | h=0.5: 61.32, h=1: 61.24, h=2: 61.13 | Noise-level (±0.1), so a weak idea. Left off: `hazard: 0`. |
| 4 | Newest version wins a tie between groups of equal value (stage 1 had this rule per deployment; the pooled heap broke ties oldest first) | **62.09** | Best. Newer releases are covered by fewer future advisories, and deployments converge, so later groups are larger. |
| 5 | Attempt 4 plus a bonus for newer targets, b × current weight × (position among allowed versions) | b=0.05: 62.08, b=0.2: 61.97; attempt 4 + hazard 0.5: 62.12 | Weak ideas. Beyond ties, a newness bonus costs closing value. The hazard combination is within noise. |

Chosen default: attempt 4, `{"name": "pool", "alpha": 0.25, "span": 7, "cap": 7, "proactive": true,
"free_join": true, "hazard": 0.0, "newest": true, "bonus": 0.0}`.

Held-out check (seeds 41–60, never used to choose): attempt 4 scores **60.05**, attempt 1 scores 59.28
(`final-41-60.txt`, `pool-41-60.txt`). The run with `--audit` passes `world_2.audit` on every quarter.
The largest size and its timing are in `final-largest.txt`.
