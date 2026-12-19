"""Run with the harness Python and exposure test directory on PYTHONPATH."""
import json
import sys

from held import score


result = score(sys.argv[1], 1)
print(json.dumps(result, indent=2))
for index, quarter in enumerate(result["quarters"], 1):
    assert "broke" not in quarter, (index, quarter)
    # quarter_score clamps regressions to zero, so compare the raw losses.
    assert quarter["loss"] <= quarter["start_loss"], (index, quarter)
    if quarter["loss"] == quarter["start_loss"]:
        print(f"Quarter {index}: tied the starting policy")
