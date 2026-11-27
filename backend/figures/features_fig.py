"""
STEP — which features push the risk up or down (picture for the GENIUS jury).

Input:  model.json (the live model made by train.py + calib.py). Read-only.
Output: results/features.png — two bar charts (any fire, sleeping fire):
        one bar per feature = its weight in the logistic regression.

Why the weights can be compared: before the regression every feature is scaled
to mean 0 and spread 1 (StandardScaler), so a weight means "how much the score
changes when this feature grows by one typical step". Red = raises the risk,
blue = lowers it. Longer bar = stronger push.

Careful: features that move together (humidity, heat, VPD) share one effect.
The model gives most of it to one of them (humidity) and small "corrections"
to the others, so a small weight with an odd sign is not a separate effect.
For "what matters most" see feat_importance.py (AUC drop when shuffled).
Run: python backend/figures/features_fig.py
"""
import json

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt

NAMES = {
    "log_energy": "lightning energy",
    "log_flashes": "number of flashes",
    "rain_storm_mm": "rain during the storm",
    "soil_before": "soil moisture before the storm",
    "tmax_after": "heat after the strike",
    "rhmin_after": "humidity after the strike",
    "vpd_after": "air thirst (VPD) after the strike",
    "elev_m": "elevation",
    "relief_m": "hilly ground (relief)",
    "dry_days": "dry days before the storm",
    "wind_after": "wind after the strike",
}

model = json.load(open(paths.MODEL))
fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
for ax, key, title in zip(axes, ("fire", "holdover"), ("Any fire", "Sleeping fire")):
    m = model[key]
    pairs = sorted(zip(m["coef"], m["features"]))  # most negative at the bottom
    w = [p[0] for p in pairs]
    ax.barh([NAMES.get(p[1], p[1]) for p in pairs], w,
            color=["#e03131" if v > 0 else "#1c7ed6" for v in w])
    ax.axvline(0, color="#444", lw=0.8)
    ax.set_title(title)
    ax.set_xlabel("weight (red raises risk, blue lowers it)")
    for i, v in enumerate(w):
        ax.text(v, i, f" {v:+.2f} " if v > 0 else f" {v:+.2f} ", va="center",
                ha="left" if v > 0 else "right", fontsize=8)
    ax.set_xlim(min(w) * 1.35, max(max(w) * 1.6, 0.4))
    print(title, ", ".join(f"{p[1]} {p[0]:+.3f}" for p in reversed(pairs)))
fig.suptitle("What pushes the risk: logistic regression weights (features scaled to the same step)")
fig.tight_layout()
fig.savefig(paths.RESULTS / "features.png", dpi=130)
print("saved results/features.png")
