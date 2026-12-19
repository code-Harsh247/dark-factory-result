"""Run with the harness Python and exposure test directory on PYTHONPATH."""
import json
import sys

from held import KEY, quarter_score, score
from world_1 import Http, World, audit, make_quarter, version


class StartingPolicy(World):
    def plan(self, slots):
        # Advance the reference run's HTTP state while applying the spec policy
        # directly to the simulator's fleet.
        self.send("/plans", self.ops, {"day": self.day, "slots": 0}, 201)
        ranked = []
        for deployment, advisory, exposure in self.pairs():
            if self.windowed(deployment):
                targets = self.closers(advisory, exposure)
                if targets:
                    due = self.due(advisory, exposure["opened_day"], self.day)
                    risk = self.risk(self.day, [(deployment, advisory, due)])
                    ranked.append((-risk, deployment, advisory, exposure["package"],
                                   min(targets, key=version)))
        upgraded = set()
        for _, deployment, _, package, target in sorted(ranked):
            if len(upgraded) == slots:
                break
            if (deployment, package) not in upgraded:
                upgraded.add((deployment, package))
                self.truth[deployment][package] = target


def play(world_type, quarter):
    service = Http(sys.argv[1])
    try:
        world = world_type(quarter, service)
        world.play()
        audit(world)
        return world.result.loss
    finally:
        service.close()


def seeded():
    quarters = []
    for seed in range(41, 51):
        quarter = make_quarter(seed, deployments=30, teams=4, packages=30,
                               advisories=100, days=45)
        start = play(StartingPolicy, quarter)
        loss = play(World, quarter)
        quarters.append(dict(seed=seed, loss=loss, start_loss=start,
                             score=quarter_score(loss, start)))
    return dict(quarters=quarters)


result = score(sys.argv[1], 1) if KEY.is_file() else seeded()
print(json.dumps(result, indent=2))
for index, quarter in enumerate(result["quarters"], 1):
    assert "broke" not in quarter, (index, quarter)
    # quarter_score clamps regressions to zero, so compare the raw losses.
    assert quarter["loss"] <= quarter["start_loss"], (index, quarter)
    if quarter["loss"] == quarter["start_loss"]:
        print(f"Quarter {index}: tied the starting policy")
