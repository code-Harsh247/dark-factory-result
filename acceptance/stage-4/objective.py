"""Measure Stage 4 over HTTP using the challenge scorer and simulator."""
from collections import deque
import json
import sys

from held import KEY, quarter_score, score
from world_1 import Http
from world_2 import order
from world_3 import holds
from world_4 import World, audit, make_quarter


class StartingPolicy(World):
    def upgrade(self, deployment, package, version):
        return dict(deployment_id=deployment, **self.named(package), version=version)

    def ordered_targets(self, package, targets):
        return sorted(targets, key=lambda version: order(package.split("/")[0], version))

    def fewest(self, deployment, package, targets, upgrades, slots, used):
        running = self.reported[deployment]
        queue = deque({package: version} for version in targets)
        seen = set()
        while queue:
            chosen = queue.popleft()
            signature = frozenset(chosen.items())
            if signature in seen:
                continue
            seen.add(signature)
            extra = [self.upgrade(deployment, key, version) for key, version in chosen.items()]
            if self.cost(upgrades + extra) > slots:
                continue
            broken = self.broken(deployment, upgrades + extra)
            if broken is None:
                return extra
            holder, _, dependency, wanted, _ = broken
            for key in dict.fromkeys((dependency, holder)):
                if key in chosen or (deployment, key) in used or key not in running:
                    continue
                for version in self.ordered_targets(key, self.targets(key)):
                    if self.older(key, running[key], version) and (
                            key == holder or holds(key.split("/")[0], version, wanted)):
                        queue.append(dict(chosen, **{key: version}))
        return []

    def plan(self, slots):
        self.send("/plans", self.ops, {"day": self.day, "slots": 0}, 201)
        ranked = []
        for deployment, advisory, exposure in self.pairs():
            if self.windowed(deployment) and self.owed(deployment, advisory):
                due = self.due(advisory, exposure["opened_day"], self.day)
                weight = self.risk(self.day, [(deployment, advisory, due)])
                package = exposure["package"]
                targets = self.ordered_targets(package, self.closers(advisory, exposure))
                if targets:
                    ranked.append((-weight, deployment, advisory, package, targets))
        ranked.sort()
        upgrades, used = [], set()
        while True:
            before = len(upgrades)
            for _, deployment, _, package, targets in ranked:
                if (deployment, package) in used:
                    continue
                for version in targets:
                    upgrade = self.upgrade(deployment, package, version)
                    combined = upgrades + [upgrade]
                    if self.cost(combined) <= slots and self.conflict(combined) is None:
                        upgrades.append(upgrade)
                        used.add((deployment, package))
                        break
            if len(upgrades) > before:
                continue
            for _, deployment, _, package, targets in ranked:
                if (deployment, package) not in used:
                    extra = self.fewest(deployment, package, targets, upgrades, slots, used)
                    if extra:
                        upgrades.extend(extra)
                        used.update((deployment, self.key_of(row)) for row in extra)
                        break
            if len(upgrades) == before:
                break
        for upgrade in upgrades:
            if self.carried(upgrade):
                self.truth[upgrade["deployment_id"]][self.key_of(upgrade)] = upgrade["version"]


def play(world_type, quarter):
    client = Http(sys.argv[1])
    try:
        world = world_type(quarter, client)
        world.play()
        audit(world)
        return world.result.loss
    finally:
        client.close()


def generated():
    results = []
    for seed in range(71, 81):
        quarter = make_quarter(seed, deployments=30, teams=4, packages=30,
                               advisories=100, days=45,
                               profile="standard" if seed % 2 else "interrupted")
        baseline = play(StartingPolicy, quarter)
        loss = play(World, quarter)
        result = dict(seed=seed, start_loss=baseline, loss=loss,
                      score=quarter_score(loss, baseline))
        print(json.dumps(result), flush=True)
        results.append(result)
    return {"quarters": results}


result = score(sys.argv[1], 4) if KEY.is_file() else generated()
print(json.dumps(result, indent=2))
for quarter in result["quarters"]:
    assert "broke" not in quarter, quarter
    assert quarter["loss"] <= quarter["start_loss"], quarter
    if quarter["loss"] == quarter["start_loss"]:
        print("Quarter tied the starting policy", quarter)
