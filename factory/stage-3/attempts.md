# Stage 3 planner attempts (R11)

## How the attempts were measured

The measuring code is the challenge's `world_3.py` (`make_quarter`, `World`, `audit`) and
`held.py` (`quarter_score`). The local tool is `stage-3/tools/simulate.py`. It plays each
quarter in process twice:
- once under the starting policy as stage 3 changes it (`planner.baseline`, R10);
- once under the candidate policy.

It reports `100 * (start - loss) / start`, floored at 0, as `held.py` does. A broken rule
(rule 3 or 4, as world_3 checks every plan) or a misreported exposure stops the quarter with
an error. No run below stopped that way.

Two sizes, each in world_3's three profiles (`standard`, `shared`, `staggered`):
- **default**: seeds 1–12, at world_3's default size (200 deployments, 60 packages, 400
  advisories, 90 days);
- **small**: seeds 1–40, at 30 deployments, 4 teams, 30 packages, 100 advisories and 45
  days. This is the size of the verifier's generated quarters, on different seeds. It shows
  how thin the margin over the starting policy gets when there is little to gain.

Logs are in `.work/builder-logs/s3/` (`a<N>-<profile>.txt`, `a<N>-small-<profile>.txt`).

## Results

The default columns are mean scores, seeds 1–12. The small columns give the mean score and,
in brackets, the lowest quarter's score.

| # | Attempt | default standard | default shared | default staggered | small standard | small shared | small staggered | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | **Bundle greedy.** Stage 2's value per (deployment, package, version), with requirements added. For each closing version, an exact mend search finds the set of upgrades of that deployment it needs: the requiring package moves to a newer release, or the required one moves into its range, trying the most valuable moves first, up to 400 nodes. Greedy by value per slot over two kinds of option: (package, version) groups whose members need no other slot, and sets that do. Then come the exact rule-4 fill, proactive upgrades that keep requirements holding, free joins, and the fill again. | 65.02 | 72.07 | 74.81 | – | – | – | Base. |
| 2 | Attempt 1 with a bug fixed. The greedy stopped once slots were full, so sets costing no slot (a second deployment joining open groups) were left out. | **65.27** | **72.26** | **74.93** | 33.18 (5.1) | 36.79 (6.6) | 30.31 (1.2) | **Kept.** |
| 3 | Attempt 2 without proactive upgrades | 65.16 | 72.22 | 74.88 | 31.57 (3.5) | 35.26 (5.0) | 28.10 (0.0) | Weak idea. It is worse everywhere, most on small quarters, where one quarter fell to the starting policy. |
| 4 | Attempt 2 with companions chosen by fewest upgrades (iterative deepening), not by value | 65.11 | 72.21 | 74.83 | 33.16 (5.1) | 36.78 (6.6) | 30.28 (1.2) | Weak idea: noise level. |
| 5 | Attempt 2 plus proactive sets: a lagging package that cannot move alone brings companions, but only to releases no known advisory covers | 65.19 | 72.25 | 74.92 | 33.41 (5.1) | 36.94 (6.6) | 30.45 (1.2) | Weak idea. Small quarters gain about 0.2, default quarters lose about 0.03. Not worth the extra search. |

The chosen default is attempt 2: `{"name": "bundle", "alpha": 0.25, "span": 7, "cap": 7,
"proactive": true, "free_join": true, "hazard": 0.0, "newest": true, "nodes": 400,
"fewest": false, "proactive_sets": false}`.

## Speed

Each request must be answered within 1 s (spec §2). Measured in process, at world_3's
largest standard size (300 deployments, 100 packages, 600 advisories, 180 days):
- The slowest plan took 0.30 s.
- Full garbage-collector passes over the quarter's state had paused single requests for up to
  0.6 s. `app/main.py` turns them off (`quiet_collector`).
- Measured alone against the held-out quarters below, with the collector set as `main.py`
  sets it, the slowest request was a plan: 0.275 s (seed 44 staggered) and 0.182 s (seed 50
  shared). The `slowest` column in `held-*.txt` reads up to 1.66 s. Those runs played 12
  quarters at once on 16 cores, without `quiet_collector` (the simulator does not call it).
  Log: `prof-held44.txt`, `prof-held50-shared.txt`.

## Held-out check of the chosen policy

Attempt 2 on seeds 41–52, at the default size and with `--audit`, so world_3's `audit`
checked every as_of read on each quarter. These seeds were not used to choose anything. All 36
quarters finished and passed the audit; none broke rule 3 or 4.

| profile | mean score | lowest quarter |
|---|---|---|
| standard | 63.63 | 58.8 |
| shared | 70.08 | 64.2 |
| staggered | 73.92 | 67.5 |

Logs: `held-standard.txt`, `held-shared.txt`, `held-staggered.txt`.

## Mutants

`mutants3.py` breaks the planner and the service one way at a time and runs the tests: 15 of
16 mutants were detected (`mutants-1.txt`). The one survivor, `no-final-fill`, removes the
second rule-4 fill that runs after proactive upgrades and free joins. It is an equivalent
mutant. Those steps only add moves, and every group they open takes a slot. So a closing set
that fits afterwards, joined with those moves, already fitted in the first exact fill. A probe
(`fillprobe.py`, `fillprobe-small.txt`) counted what the second fill added. Over 2,025 plans
in 45 small quarters (seeds 1–15, three profiles), it added 0 upgrades. The call stays as a
guard.
