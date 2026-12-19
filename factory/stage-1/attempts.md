# Stage 1: planner attempts (R25)

How I measured: `stage-1/tools/simulate.py` plays quarters from `world_1.make_quarter(seed)` (default
size: 200 deployments, 90 days) in process. It plays each quarter twice, once with the
§14 starting policy (`{"name": "baseline"}`, implemented as written) and once with the
candidate. Score = `held.quarter_score(loss, start_loss)`. Tuning used seeds 11-18. The chosen
configuration was then checked on fresh seeds 21-30, and on seeds 31-32 at `largest()` size,
with `--audit` on. Logs are in `.work/builder-logs/`.

Diagnostics behind the choices:
- With slots set to 1000, loss is about 7M per quarter, against about 31M at the real slots
  and about 70M for the starting policy. Slots are the binding constraint.
- 400 to 550 closable (deployment, package) candidates compete for 36 slots (12 at weekends)
  every day. Most open exposures are never fixed.
- In the chosen policy's loss, 93% comes from closable exposures and 70% from exposures that
  are neither exploited nor overdue.

| # | Approach | Seeds | Mean score | Verdict |
|---|---|---|---|---|
| 0 | §14 starting policy (reference) | all | 0 by definition | It ranks per exposure and moves to the *oldest* closer, which is often inside another advisory's range. It wastes slots on repeat upgrades of the same package. |
| 1 | Grouped: one candidate per (deployment, package). Target = the newer release with the least remaining weight (what it leaves open plus what it would open), newest on ties. Ranked by weight removed today. | 11-18 | 52.05 | Good idea. This is where most of the gain comes from. |
| 2 | 1, plus a window horizon: weight summed until the deployment's next window, priority = gain × wait^α. Tried α = 1, 0.75, 0.5, 0.25 (cap 7, and cap 3 at α = 0.5). | 11-18 | 45.70 / 50.51 / 53.10 / **54.24** (cap 3: 53.35) | α = 1 over-favours weekly-window deployments, because daily ones also wait in the backlog. α = 0.25 is best. A weak idea at full strength, a small gain when tempered. |
| 3 | 2 (α = 0.25), plus value over a fixed span (7, 14, 30 days, counting coming overdue ×5), plus expected exploitation from `likelihood` (rate 0.03, 0.05, 0.1). | 11-18 | span 7: **54.40**, 14: 54.27, 30: 52.77; exploit 0.03: 54.04, 0.1: 52.90 | Not a bug. Looking further ahead or pricing exploitation does not beat today's weight in a backlog this deep. Kept span 7 (marginal gain). Weak idea. |
| 4 | Preventive upgrades: (a) only in spare slots; (b) mixed into the ranking at strength 0.3, 1, 3, 10, 30 (criticality × the package's advisory severity drawn per day × lag). | 11-18 | (a) 54.34 (same as without); (b) 54.24 / 53.91 / 53.33 / 50.19 / 41.73 | Spare slots almost never occur, so (a) is harmless and kept. (b) costs more than it prevents: closing an exposure today is worth more. Weak idea. |

**Kept:** grouped targets, α = 0.25, cap 7, span 7, no exploit term, preventive upgrades only
in spare slots (the `DEFAULT` in `stage-1/app/planner.py`).

**Measured result of the kept policy (in process, audit on):**
- fresh seeds 21-30, default size: mean score **51.86** (range 44.6 to 62.2);
- seeds 31-32 at `largest()` size (300 deployments, 180 days): mean **54.65** (48.8 and 60.5);
- slowest in-process request: 0.059 s.

**Over HTTP against the container**, with the container killed (`docker restart --signal KILL`) on
day 40 of seed 11: the loss was 38007131, identical to the in-process run. The audit passed.
The slowest response was 0.072 s; that run was before the TCP_NODELAY fix, which cut
per-request latency from about 44 ms to 2 to 5 ms.
