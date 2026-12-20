"""Exposures over time (spec stage 4, "Exposures over time", "Late scans").

What a deployment runs and what an advisory covers can change for earlier days. So each
deployment's exposures are worked out from its moments in order: its scans and the changes of
the advisories of the packages it ran, each at (day, acceptance order). A `Line` is that
account. An exposure holds from the moment rule 2 starts to hold until the moment it stops,
and opens on the day of its first moment; one that stops and later holds again is a new one.
A scan that arrives after a later moment of its deployment rewrites the line from its start.
"""
from __future__ import annotations

import bisect

from . import deps
from .rules import inside


class Line:  # pylint: disable=too-few-public-methods
    """One deployment's exposures, moment by moment, as the service has been told.

    `made` lists every exposure in the order it opened, as a dict: `advisory_id`, `key`,
    `opened` (day), `closed` (the day of the moment it stopped holding, or None) and
    `changes`, a list of [day, version, via] holding from that day on."""

    __slots__ = ("running", "orders", "via", "held", "made", "last")

    def __init__(self):
        self.running: dict = {}     # key -> version text
        self.orders: dict = {}      # key -> order
        self.via: dict = {}         # key -> top-level package names
        self.held: dict = {}        # advisory -> its exposure, while it holds
        self.made: list = []
        self.last = (-1, -1)        # the latest moment applied

    def rows_at(self, day: int) -> list:
        """(advisory, version, via, opened_day) of the exposures open at the end of `day`."""
        found = []
        for record in self.made:
            if record["opened"] <= day and (record["closed"] is None or record["closed"] > day):
                changes = record["changes"]
                index = bisect.bisect_right([c[0] for c in changes], day) - 1
                _, version, via = changes[index]
                found.append((record["advisory_id"], version, via, record["opened"]))
        return found


def start(svc, base: dict | None, deployment_id: str) -> Line | None:
    """The line at the moment an imported document left off, or None without one."""
    if base is None:
        return None
    line = Line()
    running = dict(base["deployments"].get(deployment_id, {}).get("packages", {}))
    _run(svc, line, running)
    day = base["day"]
    for advisory_id, e in sorted(base["open"].get(deployment_id, {}).items()):
        record = {"advisory_id": advisory_id, "key": svc.advisory_key[advisory_id],
                  "opened": e["opened_day"], "closed": None,
                  "changes": [[day, e["version"], list(e["via"])]]}
        line.held[advisory_id] = record
        line.made.append(record)
    line.last = (day, base["seq"])
    return line


def _run(svc, line: Line, running: dict) -> None:
    line.running = running
    line.orders = {key: svc.at(key, version) for key, version in running.items()}
    line.via = deps.tops(line.orders, svc.requirements)


def apply(svc, line: Line, day: int, seq: int, running: dict | None = None,  # pylint: disable=too-many-arguments,too-many-positional-arguments
          advisory_id: str | None = None) -> None:
    """Bring `line` to moment (day, seq): a scan reporting `running`, or a change of one
    advisory."""
    if running is not None:
        _run(svc, line, running)
        check = {a for key in running for a in svc.by_package.get(key, ())} | set(line.held)
    else:
        check = {advisory_id}
    for changed in sorted(check):
        key = svc.advisory_key[changed]
        version = line.running.get(key)
        ranges = svc.covering(changed, (day, seq)) if version is not None else None
        record = line.held.get(changed)
        if ranges is None or not inside(line.orders[key], ranges):
            if record is not None:
                record["closed"] = day
                del line.held[changed]
            continue
        if record is None:
            record = {"advisory_id": changed, "key": key, "opened": day, "closed": None,
                      "changes": []}
            line.held[changed] = record
            line.made.append(record)
        change = [day, version, line.via[key]]
        changes = record["changes"]
        if changes and changes[-1][0] == day:
            changes.pop()
        if not changes or changes[-1][1:] != change[1:]:
            changes.append(change)
    line.last = (day, seq)


def build(svc, deployment_id: str, cutoff: int | None = None) -> Line | None:
    """A deployment's line from all its moments; with `cutoff`, from those accepted before
    acceptance number `cutoff` only. None when nothing has run on it yet."""
    base = svc.state["base"]
    after = base["seq"] if base is not None else 0
    moments, keys = [], set()
    if base is not None:
        keys |= set(base["deployments"].get(deployment_id, {}).get("packages", {}))
    for day, seq, running in svc.scan_log.get(deployment_id, ()):
        if cutoff is None or seq < cutoff:
            moments.append((day, seq, running, None))
            keys |= set(running)
    for key in keys:
        for advisory_id in svc.by_package.get(key, ()):
            for day, seq, *_ in svc.revs[advisory_id]:
                if seq > after and (cutoff is None or seq < cutoff):
                    moments.append((day, seq, None, advisory_id))
    moments.sort(key=lambda m: m[:2])
    line = start(svc, base, deployment_id)
    for day, seq, running, advisory_id in moments:
        if running is not None:
            line = line or Line()
            apply(svc, line, day, seq, running)
        elif line is not None:                       # nothing runs before the first scan
            apply(svc, line, day, seq, advisory_id=advisory_id)
    return line
