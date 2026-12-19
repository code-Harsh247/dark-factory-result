"""Which upgrades go on a day's plan (spec §10, §14).

Every plan obeys rules 3 and 4 of spec §1: only deployments whose windows include the day,
only packages they run, only released versions newer than the one running, at most one
upgrade per deployment and package, at most `slots` upgrades, and fewer than `slots` only
when no allowed upgrade left out would close an open exposure.

The default policy works per deployment and package rather than per exposure: one upgrade
moves the package to the released version that leaves the least weight open (current
exposures it fails to close and new ones it would open), and the candidates are ranked by the
weight they remove over the days until the deployment's next window, since a deployment left
out today stays exposed until then.
"""
from __future__ import annotations

import bisect

from .rules import BANDS, EXPLOITED, OVERDUE, fix_by, inside, parse_version, weight

DEFAULT = {"name": "group", "horizon": True, "alpha": 0.25, "exploit": 0.0, "proactive": True,
           "cap": 7, "span": 7, "mix": 0.0, "behind": 3}


def coverage(svc, package: str) -> list:
    """For each released version of `package`, oldest first, the advisories covering it."""
    found = svc.coverage.get(package)
    if found is None:
        advisories = svc.by_package.get(package, ())
        found = [frozenset(a for a in advisories if inside(at, svc.compiled[a]))
                 for at, _ in svc.sorted_releases.get(package, ())]
        svc.coverage[package] = found
    return found


def first_newer(versions: list, running: tuple) -> int:
    """Index of the first of `versions` ((tuple, text), sorted) newer than `running`."""
    return bisect.bisect_right(versions, (running, "\U0010ffff"))


def next_window(windows: list, day: int, cap: int) -> int:
    """Days from `day` until the deployment's next window after it, at most `cap`."""
    for ahead in range(1, 8):
        if (day + ahead) % 7 in windows:
            return min(ahead, cap)
    return cap


def plan(svc, day: int, slots: int, policy: dict | None = None) -> list:
    """The upgrades of the plan for `day` with `slots` slots."""
    chosen = {**DEFAULT, **(policy or {})}
    if slots <= 0:
        return []
    if chosen["name"] == "baseline":
        return baseline(svc, day, slots)
    return grouped(svc, day, slots, chosen)


def baseline(svc, day: int, slots: int) -> list:
    """The starting policy of spec §14, kept as the reference the default is measured by."""
    s = svc.state
    rows = []
    for deployment_id in sorted(s["deployments"]):
        deployment = s["deployments"][deployment_id]
        if day % 7 not in deployment["windows"]:
            continue
        for advisory_id, e in s["open"].get(deployment_id, {}).items():
            advisory = s["advisories"][advisory_id]
            running = parse_version(e["version"])
            versions = svc.sorted_releases.get(e["package"], [])
            closer = next((text for at, text in versions[first_newer(versions, running):]
                           if not inside(at, svc.compiled[advisory_id])), None)
            if closer is None:
                continue
            w = weight(deployment["criticality"], advisory["severity"],
                       advisory["exploited_day"], day, e["fix_by"])
            rows.append((-w, deployment_id, advisory_id, e["package"], closer))
    rows.sort()
    upgrades, done = [], set()
    for _, deployment_id, _, package, closer in rows:
        if len(upgrades) >= slots:
            break
        if (deployment_id, package) not in done:
            done.add((deployment_id, package))
            upgrades.append({"deployment_id": deployment_id, "package": package,
                             "version": closer})
    return upgrades


def _value(criticality, advisory, due, day, horizon, exploit) -> float:
    """The weight an exposure to `advisory` with fix-by `due` holds over `horizon` days from
    `day` on, with an unflagged advisory's exploitation expected at rate `exploit` × its
    likelihood."""
    total = 0.0
    flagged = advisory["exploited_day"] is not None and advisory["exploited_day"] <= day
    for ahead in range(horizon):
        at = day + ahead
        factor = EXPLOITED if flagged else 1 + (EXPLOITED - 1) * min(
            1.0, exploit * advisory["likelihood"] / 1000 * (ahead + 1))
        total += criticality * advisory["severity"] * factor * (OVERDUE if at > due else 1)
    return total


def grouped(svc, day: int, slots: int, p: dict) -> list:  # pylint: disable=too-many-locals
    s = svc.state
    advisories = s["advisories"]
    candidates = []        # (-priority, deployment_id, package, version)
    windowed = []
    for deployment_id in sorted(s["deployments"]):
        deployment = s["deployments"][deployment_id]
        if day % 7 not in deployment["windows"]:
            continue
        windowed.append(deployment_id)
        held = s["open"].get(deployment_id)
        if not held:
            continue
        criticality = deployment["criticality"]
        wait = next_window(deployment["windows"], day, p["cap"]) if p["horizon"] else 1
        horizon = p["span"] or wait
        packages: dict = {}
        for advisory_id, e in held.items():
            packages.setdefault(e["package"], []).append(advisory_id)
        for package in sorted(packages):
            versions = svc.sorted_releases.get(package, [])
            start = first_newer(versions, parse_version(deployment["packages"][package]))
            if start >= len(versions):
                continue
            covers = coverage(svc, package)
            opened = packages[package]
            cache = {}

            def worth(advisory_id, _held=held, _crit=criticality, _h=horizon, _c=cache):
                if advisory_id not in _c:
                    e = _held.get(advisory_id)
                    advisory = advisories[advisory_id]
                    due = e["fix_by"] if e is not None else fix_by(day, advisory["severity"])
                    _c[advisory_id] = _value(_crit, advisory, due, day, _h, p["exploit"])
                return _c[advisory_id]

            now = sum(worth(a) for a in opened)
            best = None
            for index in range(start, len(versions)):
                cover = covers[index]
                if all(a in cover for a in opened):
                    continue            # closes nothing
                gain = now - sum(worth(a) for a in cover)
                if best is None or gain >= best[0]:
                    best = (gain, versions[index][1])
            if best is None:
                continue
            priority = best[0] / horizon * wait ** p["alpha"]
            candidates.append((-priority, deployment_id, package, best[1]))
    if p["mix"] > 0:
        taken = {(d, k) for _, d, k, _ in candidates}
        candidates += [(-p["mix"] * score, d, k, v)
                       for score, d, k, v in proactive(svc, day, windowed, taken, p)]
    candidates.sort()
    upgrades = [{"deployment_id": d, "package": k, "version": v}
                for _, d, k, v in candidates[:slots]]
    if p["proactive"] and len(upgrades) < slots:
        done = {(u["deployment_id"], u["package"]) for u in upgrades}
        rows = sorted((-score, d, k, v) for score, d, k, v in proactive(svc, day, windowed, done, p))
        upgrades += [{"deployment_id": d, "package": k, "version": v}
                     for _, d, k, v in rows[:slots - len(upgrades)]]
    return upgrades


def proactive(svc, day: int, windowed: list, done: set, p: dict) -> list:  # pylint: disable=too-many-locals
    """Upgrades that close nothing today: packages that lag behind, moved to their newest
    release no known advisory covers. Scored by the advisory weight the package has drawn
    per day so far, on the deployment's criticality, growing with how far it lags."""
    s = svc.state
    rows = []
    for deployment_id in windowed:
        deployment = s["deployments"][deployment_id]
        for package, running in deployment["packages"].items():
            if (deployment_id, package) in done:
                continue
            versions = svc.sorted_releases.get(package, [])
            start = first_newer(versions, parse_version(running))
            if start >= len(versions):
                continue
            covers = coverage(svc, package)
            target = next((i for i in range(len(versions) - 1, start - 1, -1) if not covers[i]),
                          None)
            if target is None:
                continue
            drawn = sum(s["advisories"][a]["severity"] for a in svc.by_package.get(package, ()))
            behind = min(target - start + 1, p["behind"])
            score = deployment["criticality"] * (1 + drawn) / (day + 1) * behind
            rows.append((score, deployment_id, package, versions[target][1]))
    return rows


__all__ = ["plan", "baseline", "BANDS"]
