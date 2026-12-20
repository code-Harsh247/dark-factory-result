"""Requirements between the packages a deployment runs (spec stage 3, "Requirements",
"Top-level packages")."""
from __future__ import annotations

from .rules import inside
from .versions import split_key


def tops(running: dict, needs) -> dict:
    """For each package key of `running` ({key: order}), the top-level packages that reach it
    by following requirements among the packages running, as sorted package names.
    `needs(key, order)` lists what that release requires, as (key, compiled range)."""
    edges = {key: sorted({dep for dep, _ in needs(key, at) if dep in running})
             for key, at in running.items()}
    required = {dep for found in edges.values() for dep in found}
    via = {key: set() for key in running}
    for top in sorted(set(running) - required):
        name = split_key(top)[1]
        seen, stack = set(), [top]
        while stack:
            key = stack.pop()
            if key in seen:
                continue
            seen.add(key)
            via[key].add(name)
            stack.extend(edges[key])
    return {key: sorted(names) for key, names in via.items()}


def broken(running: dict, moved, needs):
    """The first requirement on or of a package in `moved` that does not hold among
    `running` ({key: order}), as (holder, required key, compiled range), or None."""
    for key in sorted(running):
        at = running[key]
        for dep, wanted in needs(key, at):
            if (key in moved or dep in moved) and \
                    (dep not in running or not inside(running[dep], wanted)):
                return key, dep, wanted
    return None
