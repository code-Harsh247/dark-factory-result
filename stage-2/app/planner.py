"""Which upgrades go on a day's plan (spec §1, §10, §14; stage 2 "Plans", "Yanked releases",
"Freezes", "A starting policy").

Every plan obeys rules 3 and 4 as stage 2 counts them. Only deployments whose windows include
the day and that are not frozen on it get upgrades. Only packages they run, and only released,
unyanked versions newer than the one running, are used. There is at most one upgrade per
deployment and package. The upgrades take at most `slots` slots: the upgrades of one `wren`,
`heron` or `crane` package to one version share a slot, and each `plain` upgrade takes its own.
Fewer than `slots` slots are used only when no allowed upgrade left out would close an open
exposure.

The default policy ("pool") values every (deployment, package, version) by the weight it
removes, as stage 1 did. It then fills the slots greedily by value per slot. A slot is either
one plain upgrade or one (package, version) group, which carries every deployment it improves.
Between groups of equal value the newest version wins. Spare slots go to proactive upgrades
of lagging packages, and deployments join an open group for free when no known advisory
covers its version. `factory/stage-2/attempts.md` records how these choices were measured.
"""
from __future__ import annotations

import bisect
import heapq
import math

from .rules import EXPLOITED, OVERDUE, fix_by, inside, weight
from .versions import split_key

DEFAULT = {"name": "pool", "alpha": 0.25, "exploit": 0.0, "cap": 7, "span": 7, "behind": 3,
           "proactive": True, "free_join": True, "hazard": 0.0, "newest": True,
           "bonus": 0.0}

HIGHEST = "\U0010ffff"


def coverage(svc, key: str) -> list:
    """For each released version of package `key`, oldest first, the advisories covering it."""
    found = svc.coverage.get(key)
    if found is None:
        advisories = svc.by_package.get(key, ())
        found = [frozenset(a for a in advisories if inside(at, svc.compiled[a]))
                 for at, _ in svc.sorted_releases.get(key, ())]
        svc.coverage[key] = found
    return found


def first_newer(versions: list, running) -> int:
    """Index of the first of `versions` ((order, text), sorted) newer than `running`."""
    return bisect.bisect_right(versions, (running, HIGHEST))


def live(svc, day: int) -> list:
    """Deployments a plan for `day` may upgrade: in a window and not frozen."""
    s = svc.state
    return [d for d in sorted(s["deployments"])
            if day % 7 in s["deployments"][d]["windows"] and not svc.is_frozen(d, day)]


def next_window(svc, deployment_id: str, windows: list, day: int, cap: int) -> int:
    """Days from `day` until the deployment can next be upgraded, at most `cap`."""
    for ahead in range(1, cap + 1):
        if (day + ahead) % 7 in windows and not svc.is_frozen(deployment_id, day + ahead):
            return ahead
    return cap


def newer(svc, key: str, running) -> list:
    """Indexes into the releases of `key` that are newer than `running` and not yanked."""
    versions = svc.sorted_releases.get(key, [])
    return [i for i in range(first_newer(versions, running), len(versions))
            if (key, versions[i][0]) not in svc.yanked]


def plan(svc, day: int, slots: int, policy: dict | None = None) -> list:
    """The upgrades of the plan for `day` with `slots` slots."""
    chosen = {**DEFAULT, **(policy or {})}
    if slots <= 0:
        return []
    if chosen["name"] == "baseline":
        return baseline(svc, day, slots)
    return pooled(svc, day, slots, chosen)


def upgrade(deployment_id: str, key: str, version: str) -> dict:
    ecosystem, package = split_key(key)
    return {"deployment_id": deployment_id, "ecosystem": ecosystem, "package": package,
            "version": version}


def baseline(svc, day: int, slots: int) -> list:  # pylint: disable=too-many-locals
    """The starting policy of spec §14 as stage 2 extends it, kept as the reference the
    default policy is measured by."""
    s = svc.state
    rows = []
    for deployment_id in live(svc, day):
        deployment = s["deployments"][deployment_id]
        for advisory_id, e in s["open"].get(deployment_id, {}).items():
            advisory = s["advisories"][advisory_id]
            key = f"{e['ecosystem']}/{e['package']}"
            versions = svc.sorted_releases.get(key, [])
            closers = [versions[i] for i in newer(svc, key, svc.at(key, deployment["packages"][key]))
                       if not inside(versions[i][0], svc.compiled[advisory_id])]
            if not closers:
                continue
            w = weight(deployment["criticality"], advisory["severity"],
                       advisory["exploited_day"], day, e["fix_by"])
            rows.append((-w, deployment_id, advisory_id, key, closers))
    rows.sort(key=lambda row: row[:3])
    upgrades, done, groups, used = [], set(), set(), 0
    for _, deployment_id, _, key, closers in rows:
        if (deployment_id, key) in done:
            continue
        plain = key.startswith("plain/")
        for at, version in closers:                 # the oldest that fits
            extra = 1 if plain or (key, at) not in groups else 0
            if used + extra <= slots:
                break
        else:
            continue                                # passed over
        used += extra
        if not plain:
            groups.add((key, at))
        done.add((deployment_id, key))
        upgrades.append(upgrade(deployment_id, key, version))
    return upgrades


def _value(criticality, advisory, due, day, horizon, exploit, hazard=0.0) -> float:  # pylint: disable=too-many-arguments,too-many-positional-arguments
    """The weight an exposure to `advisory` with fix-by `due` holds over `horizon` days from
    `day` on. An unflagged advisory may be flagged later: with `exploit`, at rate `exploit` ×
    its likelihood per day; with `hazard`, by `hazard` × the chance it is first exploited by
    then, given it is not yet. That chance is the likelihood per mille, spread over the days
    after publication with a mean of about ten."""
    total = 0.0
    flagged = advisory["exploited_day"] is not None and advisory["exploited_day"] <= day
    base = criticality * advisory["severity"]
    share = advisory["likelihood"] / 1000
    published = advisory["published_day"]
    if hazard and not flagged:
        before = share * (1 - math.exp(-max(0, day - published) / 10))
        unflagged = max(1e-9, 1 - before)
    for ahead in range(horizon):
        at = day + ahead
        if flagged:
            factor = EXPLOITED
        elif hazard:
            by = share * (1 - math.exp(-max(0, at - published) / 10))
            factor = 1 + (EXPLOITED - 1) * hazard * max(0.0, by - before) / unflagged
        else:
            factor = 1 + (EXPLOITED - 1) * min(
                1.0, exploit * advisory["likelihood"] / 1000 * (ahead + 1))
        total += base * factor * (OVERDUE if at > due else 1)
    return total


def options(svc, day: int, deployments: list, p: dict) -> dict:  # pylint: disable=too-many-locals
    """For each (deployment, package) with an open exposure that some allowed version closes:
    {order: (value, version)} over the allowed versions that close at least one of them."""
    s = svc.state
    advisories = s["advisories"]
    found = {}
    for deployment_id in deployments:
        held = s["open"].get(deployment_id)
        if not held:
            continue
        deployment = s["deployments"][deployment_id]
        criticality = deployment["criticality"]
        wait = next_window(svc, deployment_id, deployment["windows"], day, p["cap"])
        horizon = p["span"] or wait
        scale = wait ** p["alpha"] / horizon
        packages: dict = {}
        for advisory_id, e in held.items():
            packages.setdefault(f"{e['ecosystem']}/{e['package']}", []).append(advisory_id)
        cache = {}

        def worth(advisory_id, _held=held, _crit=criticality, _h=horizon, _c=cache):
            if advisory_id not in _c:
                e = _held.get(advisory_id)
                advisory = advisories[advisory_id]
                due = e["fix_by"] if e is not None else fix_by(day, advisory["severity"])
                _c[advisory_id] = _value(_crit, advisory, due, day, _h, p["exploit"],
                                         p["hazard"])
            return _c[advisory_id]

        for key in sorted(packages):
            indexes = newer(svc, key, svc.at(key, deployment["packages"][key]))
            if not indexes:
                continue
            versions, covers, opened = svc.sorted_releases[key], coverage(svc, key), packages[key]
            now = sum(worth(a) for a in opened)
            choices = {}
            last = max(1, len(indexes) - 1)
            for position, index in enumerate(indexes):
                cover = covers[index]
                if all(a in cover for a in opened):
                    continue                        # closes nothing
                at, version = versions[index]
                gain = now - sum(worth(a) for a in cover) + p["bonus"] * now * position / last
                choices[at] = (gain * scale, version)
            if choices:
                found[(deployment_id, key)] = choices
    return found


class Slots:
    """A plan being filled: who is upgraded to what, and the slots it takes."""

    def __init__(self):
        self.chosen = {}        # (deployment, key) -> (value, order, version)
        self.groups = {}        # (key, order) -> set of deployments, non-plain only
        self.used = 0

    def current(self, pair) -> float:
        got = self.chosen.get(pair)
        return got[0] if got is not None else 0.0

    def add_plain(self, pair, value, at, version) -> None:
        self.chosen[pair] = (value, at, version)
        self.used += 1

    def join(self, pair, value, at, version) -> None:
        """Put `pair` in the group of its package at `at`, opening it if needed, and leave
        any group it was in (closing that one if it empties)."""
        key = pair[1]
        old = self.chosen.get(pair)
        if old is not None:
            members = self.groups[(key, old[1])]
            members.discard(pair[0])
            if not members:
                del self.groups[(key, old[1])]
                self.used -= 1
        if (key, at) not in self.groups:
            self.groups[(key, at)] = set()
            self.used += 1
        self.groups[(key, at)].add(pair[0])
        self.chosen[pair] = (value, at, version)

    def upgrades(self) -> list:
        return [upgrade(d, key, version)
                for (d, key), (_, _, version) in sorted(self.chosen.items())]


def pooled(svc, day: int, slots: int, p: dict) -> list:  # pylint: disable=too-many-locals,too-many-branches
    deployments = live(svc, day)
    found = options(svc, day, deployments, p)
    plan_ = Slots()
    # every group a non-plain package could form today: (key, order) -> {deployment: (value, version)}
    groups: dict = {}
    by_key: dict = {}
    heap = []
    count = 0
    for (deployment_id, key), choices in found.items():
        if key.startswith("plain/"):
            value, at, version = max((v, at, text) for at, (v, text) in choices.items())
            if value > 0:
                heap.append((-value, count, "plain", (deployment_id, key), (value, at, version)))
                count += 1
            continue
        for at, (value, version) in choices.items():
            groups.setdefault((key, at), {})[deployment_id] = (value, version)
            by_key.setdefault(key, set()).add(at)
    stamp = {key: 0 for key in by_key}

    def marginal(key, at):
        members = groups[(key, at)]
        return sum(max(0.0, v - plain_current(d, key)) for d, (v, _) in members.items())

    def plain_current(d, key):
        return plan_.current((d, key))

    for key in sorted(by_key):
        for at in sorted(by_key[key], reverse=p["newest"]):
            gain = marginal(key, at)
            if gain > 0:
                heap.append((-gain, count, "group", (key, at), stamp[key]))
                count += 1
    heapq.heapify(heap)
    while heap and plan_.used < slots:
        negative, _, kind, ident, extra = heapq.heappop(heap)
        if kind == "plain":
            plan_.add_plain(ident, *extra)
            continue
        key, at = ident
        if (key, at) in plan_.groups:
            continue
        if extra != stamp[key]:                     # stale: value it again
            gain = marginal(key, at)
            if gain > 0:
                heapq.heappush(heap, (-gain, count, "group", ident, stamp[key]))
                count += 1
            continue
        if -negative <= 0:
            break
        for d, (v, version) in sorted(groups[(key, at)].items()):
            if v > plan_.current((d, key)) and (v > 0):
                plan_.join((d, key), v, at, version)
        stamp[key] += 1
        # groups left empty by the moves are free to be valued again
        for other in by_key[key]:
            if other != at and (key, other) not in plan_.groups:
                gain = marginal(key, other)
                if gain > 0:
                    heapq.heappush(heap, (-gain, count, "group", (key, other), stamp[key]))
                    count += 1
    # rule 4: with slots left, every closable (deployment, package) must be upgraded
    if plan_.used < slots:
        _close_rest(plan_, found, slots)
    if p["proactive"] and plan_.used < slots:
        _proactive(svc, day, deployments, plan_, slots, p)
    if p["free_join"]:
        _free_joins(svc, deployments, plan_)
    return plan_.upgrades()


def _close_rest(plan_: Slots, found: dict, slots: int) -> None:
    """Add the closable upgrades the greedy passed over, best first, while slots remain;
    once only free ones remain, add them all."""
    left = {pair: choices for pair, choices in found.items() if pair not in plan_.chosen}
    while left and plan_.used < slots:
        best = None
        free = []
        for pair, choices in sorted(left.items()):
            key = pair[1]
            joinable = [(v, at, text) for at, (v, text) in choices.items()
                        if not key.startswith("plain/") and (key, at) in plan_.groups]
            if joinable:
                free.append((pair, max(joinable)))
                continue
            option = max((v, at, text) for at, (v, text) in choices.items())
            if best is None or option[0] > best[1][0]:
                best = (pair, option)
        if best is None:
            for pair, (v, at, text) in free:
                plan_.join(pair, v, at, text)
            return
        pair, (v, at, text) = best
        if pair[1].startswith("plain/"):
            plan_.add_plain(pair, v, at, text)
        else:
            plan_.join(pair, v, at, text)
        del left[pair]


def proactive_rows(svc, day: int, deployments: list, done, p: dict) -> list:  # pylint: disable=too-many-locals
    """Upgrades that close nothing today: packages that lag behind, moved to their newest
    allowed release no known advisory covers. Scored by the advisory weight the package has
    drawn per day so far, on the deployment's criticality, growing with how far it lags."""
    s = svc.state
    rows = []
    for deployment_id in deployments:
        deployment = s["deployments"][deployment_id]
        for key, running in deployment["packages"].items():
            if (deployment_id, key) in done:
                continue
            indexes = newer(svc, key, svc.at(key, running))
            if not indexes:
                continue
            covers = coverage(svc, key)
            target = next((i for i in reversed(indexes) if not covers[i]), None)
            if target is None:
                continue
            drawn = sum(s["advisories"][a]["severity"] for a in svc.by_package.get(key, ()))
            behind = min(sum(1 for i in indexes if i <= target), p["behind"])
            score = deployment["criticality"] * (1 + drawn) / (day + 1) * behind
            at, version = svc.sorted_releases[key][target]
            rows.append((score, deployment_id, key, at, version))
    return rows


def _proactive(svc, day, deployments, plan_: Slots, slots: int, p: dict) -> None:
    """Spend the spare slots on proactive upgrades, by value per slot."""
    rows = proactive_rows(svc, day, deployments, plan_.chosen, p)
    bundles: dict = {}
    for score, d, key, at, version in rows:
        if key.startswith("plain/"):
            bundles[("plain", d, key)] = (score, [(d, key, at, version)])
        else:
            total, members = bundles.get(("group", key, at), (0.0, []))
            bundles[("group", key, at)] = (total + score, members + [(d, key, at, version)])
    order_ = sorted(bundles.items(), key=lambda item: (-item[1][0], item[0][1], item[0][2]))
    for name, (score, members) in order_:
        if plan_.used >= slots:
            break
        for d, key, at, version in members:
            if name[0] == "plain":
                plan_.add_plain((d, key), 0.0, at, version)
            else:
                plan_.join((d, key), 0.0, at, version)


def _free_joins(svc, deployments: list, plan_: Slots) -> None:
    """Upgrades that cost no slot: a deployment running a package another deployment is
    already moved to a version of joins that group, when no known advisory covers it."""
    s = svc.state
    if not plan_.groups:
        return
    targets: dict = {}
    for key, at in plan_.groups:
        targets.setdefault(key, []).append(at)
    for deployment_id in deployments:
        for key, running in s["deployments"][deployment_id]["packages"].items():
            if key not in targets or (deployment_id, key) in plan_.chosen:
                continue
            here = svc.at(key, running)
            versions, covers = svc.sorted_releases[key], coverage(svc, key)
            best = None
            for at in targets[key]:
                if not at > here:
                    continue
                index = bisect.bisect_left(versions, (at, ""))
                if covers[index]:
                    continue
                if best is None or at > best[0]:
                    best = (at, versions[index][1])
            if best is not None:
                plan_.join((deployment_id, key), 0.0, best[0], best[1])


__all__ = ["plan", "baseline", "DEFAULT"]
