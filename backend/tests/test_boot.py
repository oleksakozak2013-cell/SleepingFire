"""Guard: the fast bootstrap in calib.boot_ci must give the same AUC as roc_auc_score.

Why: boot_ci (calib.py) does not call roc_auc_score 500 times - it sorts the predictions
once and counts correctly ranked (fire, no-fire) pairs with weights. Fast, but easy to
break: drop the "ties count half" part (0.5 * neg) and the interval silently moves.

Checks: made-up y / p WITH many ties (p rounded to 1 decimal), 50 resamples.
  Old way: roc_auc_score(y[i], p[i]) on each resample i.
  New way: calib.boot_ci with the same seed (so the same resamples).
  The two 95 % intervals must be equal to 3 decimals.

Input:  none (made-up y / p)
Usage:  python backend/tests/test_boot.py
Output: "OK ..." or the difference; exit code 0 / 1.
"""
import sys

import numpy as np
from sklearn.metrics import roc_auc_score

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.model.calibrate import boot_ci

REPS, SEED = 50, 0


def slow_ci(y, p, reps=REPS, seed=SEED):
    # The obvious way: same random draws as boot_ci (same generator, same calls).
    rng = np.random.default_rng(seed)
    n, aucs = len(y), []
    for _ in range(reps):
        i = rng.integers(0, n, n)
        if 0 < y[i].sum() < n:
            aucs.append(roc_auc_score(y[i], p[i]))
    lo, hi = np.percentile(aucs, [2.5, 97.5])
    return [round(float(lo), 3), round(float(hi), 3)]


def main():
    rng = np.random.default_rng(42)
    n = 400
    p = np.round(rng.random(n), 1)                       # only 11 values -> many ties
    y = (rng.random(n) < 0.1 + 0.3 * p).astype(int)     # fires a bit likelier at high p
    fast, slow = boot_ci(y, p, reps=REPS, seed=SEED), slow_ci(y, p)
    if fast == slow:
        print(f"OK boot_ci {fast} = roc_auc_score {slow} ({REPS} resamples, ties)")
        return 0
    print(f"FAIL boot_ci {fast} != roc_auc_score {slow} - the fast AUC in calib.py is broken")
    return 1


if __name__ == "__main__":
    sys.exit(main())
