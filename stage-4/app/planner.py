"""Which upgrades go on a day's plan (spec §1, §10, §14; stage 2 "Plans", "Yanked releases",
"Freezes"; stage 3 "Plans", "A starting policy").

Every plan obeys rules 3 and 4 as stage 3 states them:
- Only deployments whose windows include the day and that are not frozen on it get upgrades.
- Only packages they run get upgrades, and only to released, unyanked versions newer than the
  one running.
- There is at most one upgrade per deployment and package.
- The upgrades take at most `slots` slots. The upgrades of one `wren`, `heron` or `crane`
  package to one version share a slot; each `plain` upgrade takes its own.
- Once a deployment's upgrades are carried out together, every requirement of an upgraded
  package holds, and so does every requirement on one.
- Fewer than `slots` slots are used only when no set of upgrades of one deployment that
  could join the plan together would close an open exposure. `fill` searches for such sets
  exactly, last of all, whatever the policy.

The default policy ("bundle") values every (deployment, package, version) by the weight it
removes, as stages 1 and 2 did. For each version that closes an exposure, it finds the
upgrades of the same deployment that must come with it: the smallest set it can find that
keeps every requirement holding, preferring moves that close exposures themselves. It then
fills the slots greedily by value per slot. A slot is either one plain upgrade, one
(package, version) group carrying every deployment it improves on its own, or one set
together with the slots its companions need. `factory/stage-3/attempts.md` records how
these choices were measured.

Stage 4: an exposure accepted on a day weighs nothing on that day, and rule 4 and the
starting policy leave it out. A planned upgrade is carried out only when a scan says so, and
a team may fail to carry one out. So yesterday's planned upgrades that no scan has reported
count at half their value (`unreported`). A team that got at least two upgrades on its
latest plan of the last three days, and has reported none, counts at a tenth (`silent`),
because whole teams are sometimes unable to upgrade for several days. Unflagged advisories
carry the exploitation `hazard`, since flags may come days after exploitation begins.
`factory/stage-4/attempts.md` records how these were measured.
"""
from __future__ import annotations

import bisect
import math

from .rules import EXPLOITED, OVERDUE, fix_by, inside, weight
from .versions import key_of, order, split_key

DEFAULT = {"name": "bundle", "alpha": 0.25, "exploit": 0.0, "cap": 7, "span": 7, "behind": 3,
           "proactive": True, "free_join": True, "hazard": 0.5, "newest": True,
           "nodes": 400, "fewest": False, "proactive_sets": False,
           "silent": 0.1, "silent_min": 2, "silent_days": 3, "unreported": 0.5}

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


def covering(svc, key: str, at) -> frozenset:
    """The advisories covering the release of `key` at order `at`."""
    index = bisect.bisect_left(svc.sorted_releases[key], (at, ""))
    return coverage(svc, key)[index]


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


def upgrade(deployment_id: str, key: str, version: str) -> dict:
    ecosystem, package = split_key(key)
    return {"deployment_id": deployment_id, "ecosystem": ecosystem, "package": package,
            "version": version}


def plan(svc, day: int, slots: int, policy: dict | None = None) -> list:
    """The upgrades of the plan for `day` with `slots` slots."""
    chosen = {**DEFAULT, **(policy or {})}
    if slots <= 0:
        return []
    if chosen["name"] == "baseline":
        return baseline(svc, day, slots)
    return bundled(svc, day, slots, chosen)


# ---- a plan being built --------------------------------------------------------------------

class Draft:
    """A plan being built: the moves per deployment, the groups they form, the slots used."""

    def __init__(self, svc, day: int, slots: int):
        self.svc, self.day, self.slots = svc, day, slots
        self.moves: dict = {}       # deployment -> {key: (order, version)}
        self.members: dict = {}     # (key, order) -> deployments, for non-plain packages
        self.used = 0
        self.stamp: dict = {}       # deployment -> how many times its moves changed
        self._running: dict = {}
        self._users: dict = {}

    def running(self, deployment_id: str) -> dict:
        if deployment_id not in self._running:
            self._running[deployment_id] = self.svc.running(deployment_id)
        return self._running[deployment_id]

    def users(self, deployment_id: str) -> dict:
        """{key: packages whose running release requires it} on a deployment."""
        if deployment_id not in self._users:
            found: dict = {}
            for key, at in self.running(deployment_id).items():
                for dep, _ in self.svc.requirements(key, at):
                    found.setdefault(dep, []).append(key)
            self._users[deployment_id] = found
        return self._users[deployment_id]

    def cost(self, deployment_id: str, bundle: dict):
        """The slots `bundle` ({key: (order, version)}) adds on a deployment, or None when it
        moves a package the deployment already moves elsewhere."""
        have = self.moves.get(deployment_id, {})
        extra, opened = 0, set()
        for key, (at, _) in bundle.items():
            if key in have:
                if have[key][0] != at:
                    return None
                continue
            if key.startswith("plain/"):
                extra += 1
            elif (key, at) not in self.members and (key, at) not in opened:
                opened.add((key, at))
                extra += 1
        return extra

    def problem(self, deployment_id: str, bundle: dict):
        """The first requirement left broken once the deployment's moves and `bundle` are
        carried out together, or None (rule 3, stage 3)."""
        have = self.moves.get(deployment_id, {})
        running = self.running(deployment_id)
        needs = self.svc.requirements
        moved = {**have, **bundle}
        if not moved:
            return None

        def now(key):
            pair = moved.get(key)
            return pair[0] if pair is not None else running.get(key)

        for key in sorted(moved):
            for dep, wanted in needs(key, moved[key][0]):
                there = now(dep)
                if there is None or not inside(there, wanted):
                    return key, dep, wanted
        users = self.users(deployment_id)
        for key in sorted(moved):
            for user in users.get(key, ()):
                if user in moved:
                    continue
                for dep, wanted in needs(user, running[user]):
                    if dep == key and not inside(moved[key][0], wanted):
                        return user, dep, wanted
        return None

    def fits(self, deployment_id: str, bundle: dict) -> bool:
        """Whether rule 3 lets `bundle` join the plan."""
        extra = self.cost(deployment_id, bundle)
        return extra is not None and self.used + extra <= self.slots and \
            self.problem(deployment_id, bundle) is None

    def add(self, deployment_id: str, bundle: dict) -> None:
        self.stamp[deployment_id] = self.stamp.get(deployment_id, 0) + 1
        have = self.moves.setdefault(deployment_id, {})
        for key, (at, version) in sorted(bundle.items()):
            if key in have:
                continue
            have[key] = (at, version)
            if key.startswith("plain/"):
                self.used += 1
            else:
                if (key, at) not in self.members:
                    self.members[(key, at)] = set()
                    self.used += 1
                self.members[(key, at)].add(deployment_id)

    def moved(self, deployment_id: str, key: str) -> bool:
        return key in self.moves.get(deployment_id, {})

    def upgrades(self) -> list:
        return [upgrade(d, key, version) for d in sorted(self.moves)
                for key, (_, version) in sorted(self.moves[d].items())]


def complete(draft: Draft, deployment_id: str, seed: dict, nodes: int | None = None,  # pylint: disable=too-many-arguments
             fewest: bool = False, rank=None):
    """A set of upgrades of one deployment holding `seed` that rule 3 lets join `draft`
    together, or None. A requirement left broken is mended by moving the required package
    into its range or the requiring package to any newer release, each package at most
    once; every such set is built that way, so the search is exact unless `nodes` stops it
    first. With `fewest`, a set with the fewest upgrades. `rank(key, order)` orders the
    choices tried first (lowest first); oldest first without it."""
    svc = draft.svc
    running = draft.running(deployment_id)
    have = draft.moves.get(deployment_id, {})
    budget = [nodes]
    cache: dict = {}

    def choices(key: str) -> list:
        if key not in cache:
            versions = svc.sorted_releases.get(key, [])
            found = [versions[i] for i in newer(svc, key, running[key])] \
                if key in running and key not in have else []
            if rank is not None:
                found.sort(key=lambda pair: rank(key, pair[0]))
            cache[key] = found
        return cache[key]

    def search(chosen: dict, depth, seen: set):
        state = frozenset((k, v[0]) for k, v in chosen.items())
        if state in seen:
            return None
        seen.add(state)
        if budget[0] is not None:
            if budget[0] <= 0:
                return None
            budget[0] -= 1
        extra = draft.cost(deployment_id, chosen)
        if extra is None or draft.used + extra > draft.slots:
            return None
        problem = draft.problem(deployment_id, chosen)
        if problem is None:
            return chosen
        if depth == 0:
            return None
        holder, dep, wanted = problem
        options = []
        if dep not in chosen:
            options += [(dep, pair) for pair in choices(dep) if inside(pair[0], wanted)]
        if holder not in chosen:
            options += [(holder, pair) for pair in choices(holder)]
        for key, pair in options:
            found = search({**chosen, key: pair}, None if depth is None else depth - 1, seen)
            if found is not None:
                return found
        return None

    if not fewest:
        return search(dict(seed), None, set())
    most = len(running) - len(seed)
    for depth in range(0, max(0, most) + 1):
        found = search(dict(seed), depth, set())
        if found is not None:
            return found
    return None


def closers(svc, deployment_id: str, advisory_id: str, key: str) -> list:
    """Released, unyanked versions newer than the one running that close the exposure,
    oldest first, as (order, version)."""
    versions = svc.sorted_releases.get(key, [])
    running = svc.at(key, svc.state["deployments"][deployment_id]["packages"][key])
    return [versions[i] for i in newer(svc, key, running)
            if not inside(versions[i][0], svc.compiled[advisory_id])]


def fill(draft: Draft, value=None) -> None:
    """Rule 4 as stage 3 replaces it: while slots are left, add a set of upgrades of one
    deployment that closes an open exposure not accepted on the plan's day (stage 4), the
    most valuable per slot first, until no such set fits. The search is the exact one of
    `complete`."""
    svc = draft.svc
    s = svc.state
    deployments = [d for d in live(svc, draft.day) if s["open"].get(d)]
    while draft.used < draft.slots:
        best = None
        for deployment_id in deployments:
            for advisory_id, e in sorted(s["open"][deployment_id].items()):
                key = f"{e['ecosystem']}/{e['package']}"
                if draft.moved(deployment_id, key) or \
                        svc.accepted_until(deployment_id, advisory_id, draft.day) is not None:
                    continue
                for pair in closers(svc, deployment_id, advisory_id, key):
                    found = complete(draft, deployment_id, {key: pair})
                    if found is None:
                        continue
                    extra = draft.cost(deployment_id, found)
                    worth = sum(value(deployment_id, k, at) for k, (at, _) in found.items()) \
                        if value is not None else 0.0
                    score = (worth / max(extra, 0.5), -extra)
                    if best is None or score > best[0]:
                        best = (score, deployment_id, found)
                    break
        if best is None:
            return
        draft.add(best[1], best[2])


# ---- the starting policy -------------------------------------------------------------------

def baseline(svc, day: int, slots: int) -> list:  # pylint: disable=too-many-locals
    """The starting policy of spec §14 as stages 3 and 4 change it, kept as the reference the
    default policy is measured by: exposures accepted on the plan's day are left off."""
    s = svc.state
    rows = []
    for deployment_id in live(svc, day):
        deployment = s["deployments"][deployment_id]
        for advisory_id, e in s["open"].get(deployment_id, {}).items():
            if svc.accepted_until(deployment_id, advisory_id, day) is not None:
                continue
            advisory = s["advisories"][advisory_id]
            key = f"{e['ecosystem']}/{e['package']}"
            w = weight(deployment["criticality"], advisory["severity"],
                       advisory["exploited_day"], day, e["fix_by"])
            rows.append((-w, deployment_id, advisory_id, key))
    rows.sort()
    draft = Draft(svc, day, slots)
    while True:
        while True:                                 # walk until a walk adds nothing
            added = False
            for _, deployment_id, advisory_id, key in rows:
                if draft.moved(deployment_id, key):
                    continue
                for pair in closers(svc, deployment_id, advisory_id, key):   # oldest first
                    if draft.fits(deployment_id, {key: pair}):
                        draft.add(deployment_id, {key: pair})
                        added = True
                        break
            if not added:
                break
        for _, deployment_id, advisory_id, key in rows:   # then one set, the fewest upgrades
            if draft.moved(deployment_id, key):
                continue
            best = None
            for pair in closers(svc, deployment_id, advisory_id, key):
                found = complete(draft, deployment_id, {key: pair}, fewest=True)
                if found is not None and (best is None or len(found) < len(best)):
                    best = found
            if best is not None:
                draft.add(deployment_id, best)
                break
        else:
            return draft.upgrades()


# ---- the default policy --------------------------------------------------------------------

def _value(criticality, advisory, due, day, horizon, exploit, hazard=0.0,  # pylint: disable=too-many-arguments,too-many-positional-arguments
           until=None) -> float:
    """The weight an exposure to `advisory` with fix-by `due` holds over `horizon` days from
    `day` on; nothing on the days to `until` it is accepted (stage 4). An unflagged advisory may be flagged later: with `exploit`, at rate `exploit` ×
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
        if until is not None and at <= until:
            continue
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


def silent(svc, day: int, p: dict) -> set:
    """Teams that seem unable to carry out upgrades for now (stage 4, "Upgrades that fail"):
    on the latest plan of the last `silent_days` days that gave the team upgrades, it got at
    least `silent_min` and none of them has been reported by a scan since."""
    if p["silent"] >= 1:
        return set()
    s = svc.state
    decided: dict = {}
    for back in range(1, p["silent_days"] + 1):
        plan = s["plans"].get(str(day - back))
        if plan is None:
            continue
        done: dict = {}
        for u in plan["upgrades"]:
            deployment = s["deployments"][u["deployment_id"]]
            key = key_of(u["ecosystem"], u["package"])
            running = deployment["packages"].get(key)
            done.setdefault(deployment["team_id"], []).append(
                running is not None and
                order(u["ecosystem"], running) >= order(u["ecosystem"], u["version"]))
        for team, reported in done.items():
            decided.setdefault(team, len(reported) >= p["silent_min"] and not any(reported))
    return {team for team, quiet in decided.items() if quiet}


def unreported(svc, day: int) -> set:
    """(deployment, key) of yesterday's planned upgrades that no scan has reported yet: each
    either failed or is reported late."""
    s = svc.state
    plan = s["plans"].get(str(day - 1))
    found = set()
    for u in plan["upgrades"] if plan else ():
        key = key_of(u["ecosystem"], u["package"])
        running = s["deployments"][u["deployment_id"]]["packages"].get(key)
        if running is not None and \
                order(u["ecosystem"], running) < order(u["ecosystem"], u["version"]):
            found.add((u["deployment_id"], key))
    return found


class Values:
    """What moving a package on a deployment to a version is worth today: the weight of the
    exposures it closes less the weight of those it opens, over the policy's horizon,
    scaled by how long the deployment would wait for its next window."""

    def __init__(self, svc, day: int, p: dict):
        self.svc, self.day, self.p = svc, day, p
        self.scale: dict = {}
        self.worth: dict = {}
        self.memo: dict = {}
        self.held: dict = {}
        self.silent = silent(svc, day, p)
        self.unreported = unreported(svc, day) if p["unreported"] < 1 else set()

    def _deployment(self, deployment_id: str):
        if deployment_id not in self.scale:
            deployment = self.svc.state["deployments"][deployment_id]
            wait = next_window(self.svc, deployment_id, deployment["windows"], self.day,
                               self.p["cap"])
            horizon = self.p["span"] or wait
            scale = wait ** self.p["alpha"] / horizon
            if deployment["team_id"] in self.silent:
                scale *= self.p["silent"]
            self.scale[deployment_id] = (scale, horizon)
        return self.scale[deployment_id]

    def _worth(self, deployment_id: str, advisory_id: str) -> float:
        found = self.worth.get((deployment_id, advisory_id))
        if found is None:
            s = self.svc.state
            e = s["open"].get(deployment_id, {}).get(advisory_id)
            advisory = s["advisories"][advisory_id]
            due = e["fix_by"] if e is not None else fix_by(self.day, advisory["severity"])
            _, horizon = self._deployment(deployment_id)
            found = _value(s["deployments"][deployment_id]["criticality"], advisory, due,
                           self.day, horizon, self.p["exploit"], self.p["hazard"],
                           self.svc.accepted_until(deployment_id, advisory_id, self.day))
            self.worth[(deployment_id, advisory_id)] = found
        return found

    def __call__(self, deployment_id: str, key: str, at) -> float:
        memo_key = (deployment_id, key, at)
        if memo_key not in self.memo:
            if deployment_id not in self.held:
                by_key: dict = {}
                for a, e in self.svc.state["open"].get(deployment_id, {}).items():
                    by_key.setdefault(f"{e['ecosystem']}/{e['package']}", []).append(a)
                self.held[deployment_id] = by_key
            held = self.held[deployment_id].get(key, ())
            now = sum(self._worth(deployment_id, a) for a in held)
            later = sum(self._worth(deployment_id, a) for a in covering(self.svc, key, at))
            scale, _ = self._deployment(deployment_id)
            if (deployment_id, key) in self.unreported:
                scale *= self.p["unreported"]
            self.memo[memo_key] = (now - later) * scale
        return self.memo[memo_key]


def candidates(draft: Draft, value: Values, p: dict) -> list:
    """For each deployment and open-exposure package, each version that closes something:
    (deployment, key, order, the set of upgrades it needs, its value)."""
    svc = draft.svc
    s = svc.state
    found = []
    for deployment_id in live(svc, draft.day):
        held = s["open"].get(deployment_id)
        if not held:
            continue
        keys = sorted({f"{e['ecosystem']}/{e['package']}" for e in held.values()})
        for key in keys:
            for index in newer(svc, key, draft.running(deployment_id)[key]):
                at, version = svc.sorted_releases[key][index]
                worth = value(deployment_id, key, at)
                if worth <= 0:
                    continue
                bundle = complete(draft, deployment_id, {key: (at, version)}, p["nodes"],
                                  fewest=p["fewest"],
                                  rank=lambda k, a, _d=deployment_id: (-value(_d, k, a),))
                if bundle is None:
                    continue
                total = sum(value(deployment_id, k, a) for k, (a, _) in bundle.items())
                if total > 0:
                    found.append((deployment_id, key, at, bundle, total, index))
    return found


def bundled(svc, day: int, slots: int, p: dict) -> list:  # pylint: disable=too-many-locals,too-many-branches
    """The default policy: greedy by value per slot over groups and sets, then rule 4."""
    draft = Draft(svc, day, slots)
    value = Values(svc, day, p)
    found = candidates(draft, value, p)
    checked: dict = {}          # candidate -> (stamp of its deployment, whether rule 3 holds)
    while True:                 # once slots are full, sets that cost nothing still join
        groups: dict = {}       # (key, order) -> [(deployment, bundle, value)]
        best = None
        for index, (deployment_id, key, at, bundle, total, place) in enumerate(found):
            if draft.moved(deployment_id, key):
                continue
            extra = draft.cost(deployment_id, bundle)
            if extra is None:
                continue
            stamp = draft.stamp.get(deployment_id, 0)
            seen = checked.get(index)
            if seen is None or seen[0] != stamp:
                seen = (stamp, draft.problem(deployment_id, bundle) is None)
                checked[index] = seen
            if not seen[1]:
                continue
            alone = not key.startswith("plain/") and \
                extra == draft.cost(deployment_id, {key: bundle[key]})
            if alone:
                groups.setdefault((key, at), []).append((deployment_id, bundle, total, place))
                continue
            if draft.used + extra > slots:
                continue
            score = (total / extra if extra else math.inf, place if p["newest"] else -place,
                     deployment_id, key)
            if best is None or score > best[0]:
                best = (score, [(deployment_id, bundle)])
        for (key, at), members in groups.items():
            extra = 0 if (key, at) in draft.members else 1
            if draft.used + extra > slots:
                continue
            place = members[0][3]
            members = _distinct(members)
            total = sum(v for _, _, v in members)
            score = (total / extra if extra else math.inf, place if p["newest"] else -place,
                     "", key)
            if best is None or score > best[0]:
                best = (score, [(d, b) for d, b, _ in members])
        if best is None:
            break
        for deployment_id, bundle in best[1]:
            if draft.fits(deployment_id, bundle):
                draft.add(deployment_id, bundle)
    fill(draft, value)
    if p["proactive"] and draft.used < slots:
        _proactive(draft, p)
    if p["free_join"]:
        _free_joins(draft)
    fill(draft, value)
    return draft.upgrades()


def _distinct(members: list) -> list:
    """One entry per deployment: its most valuable."""
    best: dict = {}
    for deployment_id, bundle, total, _ in members:
        if deployment_id not in best or total > best[deployment_id][2]:
            best[deployment_id] = (deployment_id, bundle, total)
    return [best[d] for d in sorted(best)]


def proactive_rows(draft: Draft, p: dict) -> list:  # pylint: disable=too-many-locals
    """Upgrades that close nothing today: packages that lag behind, moved to their newest
    allowed release no known advisory covers. Scored by the advisory weight the package has
    drawn per day so far, on the deployment's criticality, growing with how far it lags."""
    svc, day = draft.svc, draft.day
    s = svc.state
    rows = []
    for deployment_id in live(svc, day):
        deployment = s["deployments"][deployment_id]
        for key, running in deployment["packages"].items():
            if draft.moved(deployment_id, key):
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


def _proactive(draft: Draft, p: dict) -> None:
    """Spend the spare slots on proactive upgrades, by value per slot."""
    bundles: dict = {}
    for score, d, key, at, version in proactive_rows(draft, p):
        if key.startswith("plain/"):
            bundles[("plain", d, key)] = (score, [(d, key, at, version)])
        else:
            total, members = bundles.get(("group", key, at), (0.0, []))
            bundles[("group", key, at)] = (total + score, members + [(d, key, at, version)])
    ranked = sorted(bundles.items(), key=lambda item: (-item[1][0], item[0][1], item[0][2]))
    for _, (_, members) in ranked:
        if draft.used >= draft.slots:
            break
        for d, key, at, version in members:
            if draft.fits(d, {key: (at, version)}):
                draft.add(d, {key: (at, version)})
            elif p["proactive_sets"] and not draft.moved(d, key):
                found = _clean_set(draft, d, {key: (at, version)}, p)
                if found is not None:
                    draft.add(d, found)


def _clean_set(draft: Draft, deployment_id: str, seed: dict, p: dict):
    """A set holding `seed` that rule 3 lets join, moving every package to a release no
    known advisory covers, newest first; or None."""
    svc = draft.svc

    def rank(key, at):
        place = bisect.bisect_left(svc.sorted_releases[key], (at, ""))
        return (1 if covering(svc, key, at) else 0, -place)

    found = complete(draft, deployment_id, seed, p["nodes"], rank=rank)
    if found is None or any(covering(svc, k, a) for k, (a, _) in found.items()):
        return None
    return found


def _free_joins(draft: Draft) -> None:
    """Upgrades that cost no slot: a deployment running a package another deployment is
    already moved to a version of joins that group, when no known advisory covers it and
    every requirement still holds."""
    svc = draft.svc
    s = svc.state
    if not draft.members:
        return
    targets: dict = {}
    for key, at in draft.members:
        targets.setdefault(key, []).append(at)
    for deployment_id in live(svc, draft.day):
        for key, running in s["deployments"][deployment_id]["packages"].items():
            if key not in targets or draft.moved(deployment_id, key):
                continue
            here = svc.at(key, running)
            versions, covers = svc.sorted_releases[key], coverage(svc, key)
            for at in sorted(targets[key], reverse=True):
                if not at > here:
                    continue
                index = bisect.bisect_left(versions, (at, ""))
                if covers[index]:
                    continue
                bundle = {key: (at, versions[index][1])}
                if draft.fits(deployment_id, bundle):
                    draft.add(deployment_id, bundle)
                    break


__all__ = ["plan", "baseline", "DEFAULT"]
