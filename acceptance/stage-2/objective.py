"""Measure candidate loss with the challenge simulator and scorer."""
import json
import sys

from held import KEY, quarter_score, score
from world_1 import Http
from world_2 import World, audit, make_quarter, order


class StartingPolicy(World):
    def plan(self, slots):
        self.send("/plans", self.ops, {"day": self.day, "slots": 0}, 201)
        ranked = []
        for deployment, advisory, exposure in self.pairs():
            if self.windowed(deployment):
                due = self.due(advisory, exposure["opened_day"], self.day)
                risk = self.risk(self.day, [(deployment, advisory, due)])
                ranked.append((-risk, deployment, advisory, exposure))
        upgrades, used = [], set()
        for _, deployment, advisory, exposure in sorted(ranked):
            key = exposure["package"]
            if (deployment, key) in used:
                continue
            for target in sorted(self.closers(advisory, exposure),
                                 key=lambda version: order(key.split("/")[0], version)):
                upgrade = dict(deployment_id=deployment, **self.named(key), version=target)
                if self.cost(upgrades + [upgrade]) <= slots:
                    upgrades.append(upgrade)
                    used.add((deployment, key))
                    self.truth[deployment][key] = target
                    break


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
    for seed in range(51, 61):
        quarter = make_quarter(seed, deployments=30, teams=4, packages=30,
                               advisories=100, days=45)
        baseline = play(StartingPolicy, quarter)
        loss = play(World, quarter)
        results.append(dict(seed=seed, start_loss=baseline, loss=loss,
                            score=quarter_score(loss, baseline)))
    return {"quarters": results}


result = score(sys.argv[1], 2) if KEY.is_file() else generated()
print(json.dumps(result, indent=2))
for quarter in result["quarters"]:
    assert "broke" not in quarter, quarter
    assert quarter["loss"] <= quarter["start_loss"], quarter
    if quarter["loss"] == quarter["start_loss"]:
        print("Quarter tied the starting policy", quarter)
