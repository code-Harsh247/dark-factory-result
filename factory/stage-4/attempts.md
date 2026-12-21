# Stage 4 planner attempts (R15)

## How the attempts were measured

The measuring code is the challenge's `world_4.py` (`make_quarter`, `World`, `audit`) and
`held.py` (`quarter_score`). I read it first. Four points in it decide what a planner can
gain this stage:
- a planned upgrade fails 10% of the time;
- in the `interrupted` profile, half the teams carry out no upgrades for 4 days in every 12;
- 8% of changes are reported up to 14 days late, so a carried-out upgrade can look as if it
  failed;
- 35% of exploit flags arrive 1 to 7 days after exploitation began, while the loss counts the
  true days (`truth=True`).

Accepted exposures weigh nothing in the loss while they are accepted.

The local tool is `stage-4/tools/simulate.py`. It plays each quarter in process twice:
- once under the starting policy as stage 4 changes it (`planner.baseline`, R14: exposures
  accepted on the plan's day left off);
- once under the candidate policy.

It reports `100 * (start - loss) / start`, floored at 0, as `held.py` does. A broken rule or a
misreported exposure stops a quarter with an error (`FAILED` in the log). No run below had
one.

Quarters:
- **tuning**: seeds 1–6 at world_4's default size (200 deployments, 8 teams, 60 packages,
  400 advisories, 90 days), in each of world_4's four profiles (`standard`, `shared`,
  `staggered`, `interrupted`). That is 24 quarters per attempt.
- **held out**: seeds 101–106, same size and profiles, 24 quarters. Only attempts 1, 3 and 5
  were played on them, after tuning was over.
- **small**: seeds 1–40 at 30 deployments, 4 teams, 30 packages, 100 advisories and 45 days,
  in `standard` and `interrupted`. That is 80 quarters, the shape of the verifier's generated
  quarters on other seeds. They check that no quarter loses to the starting policy when there
  is little to gain.

Logs are in `.work/builder-logs/s4/`:
- `a<N>-<profile>.txt` for tuning;
- `h<N>-<profile>.txt` for held out;
- `s<N>-small-<profile>.txt` for small.

The runners are `runall.sh` and `runsmall.sh`. Starting-policy losses are cached in
`cache-*.json`.

## Results (tuning: mean score, seeds 1–6; lowest quarter in brackets)

| # | Attempt | standard | shared | staggered | interrupted | mean | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | Stage 3's default policy (`bundle`), with stage 4's accepted handling: an accepted exposure weighs 0 on the days to `until`; rule 4's fill and the baseline skip exposures accepted on the plan's day | 58.10 (47.8) | 63.85 (53.9) | 66.95 (59.9) | 57.35 (44.7) | 61.56 | The reference. |
| 2 | 1, plus `silent` 0.1. A team that got at least 2 upgrades on its latest plan of the last 3 days, and has reported none of them, has its deployments' values scaled by 0.1. | 58.30 (47.6) | 64.20 (55.8) | 67.03 (60.0) | 61.63 (51.3) | 62.79 | A good idea: +4.3 on interrupted, at least level elsewhere. |
| 3 | 2, plus `unreported` 0.5. Yesterday's planned upgrades that no scan has reported count at half value: each either failed (retrying helps) or is reported late (retrying wastes a slot). | 59.22 (49.0) | 64.33 (56.2) | 66.98 (60.1) | 61.73 (51.3) | 63.07 | Small gain (+0.28), mostly standard. |
| 4 | 2, plus a second rule-4 fill that lets slots left over close exposures accepted on the plan's day | 58.30 | 64.20 | 67.03 | 61.63 | 62.79 | Identical to 2 on every quarter. At this size the slots are always used before the fill runs. Weak idea; removed. |
| 5 | 3, plus `hazard` 0.5: an unflagged advisory's expected ×10 from exploitation not yet flagged (likelihood ‰, first exploit about 10 days after publication) | 59.80 (49.6) | 64.12 (54.8) | 66.70 (58.7) | 62.07 (51.4) | 63.17 | Within noise of 3 (+0.10, mixed across profiles), as in stage 2. |

None of the poor results was a bug. Attempt 4 never ran its new step: the plans it would have
changed have no slot left over. Attempt 5's term is the stage-2 hazard reused. Its small and
mixed effect matches stage 2's finding that exploitation hazard is noise-level. The late
flags of stage 4 lift it only a little.

## Held out (seeds 101–106, mean score; lowest quarter in brackets)

| # | standard | shared | staggered | interrupted | mean |
|---|---|---|---|---|---|
| 1 | 65.38 | 69.97 | 69.85 | 65.57 | 67.69 |
| 3 | 66.78 | 70.37 | 69.98 | 68.08 | 68.80 |
| 5 | 66.52 | 70.45 | 70.45 | 67.97 | 68.85 |

The tuning ranking holds on seeds the attempts were not chosen on:
- 3 and 5 both beat 1 in every profile;
- 5 stays a hair ahead of 3 (+0.05).

Over all 48 quarters:
- attempt 5: 66.01;
- attempt 3: 65.94;
- attempt 1: 64.63.

## Small quarters (seeds 1–40; mean score; lowest three quarters)

| # | standard | interrupted | quarters worse than the starting policy |
|---|---|---|---|
| 1 | 37.24 (3.1, 15.5, 15.9) | 50.96 (3.9, 14.7, 17.7) | 0 of 80 |
| 5 | 37.56 (5.6, 15.9, 17.0) | 52.64 (6.3, 15.5, 21.8) | 0 of 80 |

## Kept

Attempt 5 is the default. Planner `DEFAULT` changes from stage 3: `"silent": 0.1,
"silent_min": 2, "silent_days": 3, "unreported": 0.5, "hazard": 0.5`. Everything else is as
stage 3 kept it.

Measured results of attempt 5:
- tuning mean **63.17** (standard 59.80, shared 64.12, staggered 66.70, interrupted 62.07);
- held-out mean **68.85**;
- small: 37.56 standard and 52.64 interrupted, with no quarter at or below the starting
  policy.

Its gain over attempt 3 is within noise. It is kept because it measured best on both the
tuning and the held-out quarters.

Slowest requests, each quarter played alone and timed per request:
- attempt 1, interrupted seed 1: 0.308 s (`.work/builder-logs/s4-prof-int1.txt`);
- attempt 5, interrupted seed 1: 0.254 s (`.work/builder-logs/s4/prof-int1-a5.txt`);
- attempt 5, shared seed 2: 0.286 s (`.work/builder-logs/s4/prof-shared2-a5.txt`).

All three are under world_4's 1 s limit.
