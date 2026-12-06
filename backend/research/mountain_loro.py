"""HONEST ACCURACY OF THE MOUNTAIN BRANCH (СВІТ-92, reads only, model.json NOT touched)
Why: the mountain branch (model/mountain.py) is in the live map since СВІТ-85. It was chosen
  with a rank blend inside the tested season; here it is checked through the LIVE code with
  every western season left out in turn, after the latest retraining.
What it does: for each western season - any-fire model and mountain.build trained WITHOUT it,
  then on its mountain cells (lon <= -110, elev >= 1500 m): AUC of the sleeping fire for the
  usual map score vs the branch score, paired bootstrap 200 (95% interval of the difference).
  Rule fixed in advance: branch worse outside noise (interval below 0) in >= 2 seasons ->
  queue item "switch off or lower WEIGHT"; otherwise keep.
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/mountain_loro.json
Run:    python backend/research/mountain_loro.py              (about a minute)
        python backend/research/mountain_loro.py --selftest

Чи гірська гілка справді не шкодить: кожен західний сезон по черзі відкладено.
"""
import json, sys

from sleeping_fire import paths
from sleeping_fire.model import mountain
from research.loro_check import load
from research.mountain_blend_map import branch_check

OUT = paths.RESULTS / "mountain_loro.json"
MAX_WORSE = 2


def verdict(by_season):
    worse = [s for s, r in by_season.items() if r["diff_hi"] < 0]
    better = [s for s, r in by_season.items() if r["diff_lo"] > 0]
    keep = len(worse) < MAX_WORSE
    return {"seasons_tested": len(by_season), "better": better, "worse": worse,
            "keep_branch": keep, "weight": mountain.WEIGHT,
            "next": "keep the branch" if keep else "queue item: switch off or lower WEIGHT"}


def selftest():
    rows = {"a": {"diff_lo": 0.01, "diff_hi": 0.02}, "b": {"diff_lo": -0.03, "diff_hi": -0.01},
            "c": {"diff_lo": -0.01, "diff_hi": 0.01}}
    v = verdict(rows)
    assert v["better"] == ["a"] and v["worse"] == ["b"] and v["keep_branch"]
    rows["c"] = {"diff_lo": -0.02, "diff_hi": -0.001}
    assert not verdict(rows)["keep_branch"]
    print("selftest OK")


def main():
    parts, weight = load()
    parts = {k: v.dropna(subset=["elev_m"]).reset_index(drop=True)
             for k, v in parts.items() if weight[k] >= 1}
    by_season = branch_check(parts)
    v = verdict(by_season)
    json.dump({"rule": f"branch worse (95% CI < 0) in >= {MAX_WORSE} seasons -> switch off/lower",
               "verdict": v, "by_season": by_season},
              open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(v, ensure_ascii=False), "записано", OUT)


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
