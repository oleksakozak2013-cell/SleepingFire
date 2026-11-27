"""Delay histogram in two languages (en/uk) for the About page.

Input: results_west/fires_matched.csv (made by analyze.py)
Output: results_west/delays_en.png, results_west/delays_uk.png
The site shows the picture that matches the page language.
Run: python backend/figures/delays_fig.py
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sleeping_fire.config import MAX_DELAY_DAYS, HOLDOVER_HOURS, RESULTS

TEXT = {
    "en": dict(title="How long fires “slept” after lightning",
               x="days from the last nearby strike to fire discovery",
               y="fires", line="1 day: longer = sleeping fire"),
    "uk": dict(title="Скільки пожежі «спали» після блискавки",
               x="днів від останнього удару поруч до виявлення пожежі",
               y="пожеж", line="1 доба: довше — спляча пожежа"),
}


def draw(delay_h, out_dir):
    """Draw one histogram per language; delay_h is a Series of hours (NaN = no strike nearby)."""
    d = pd.Series(delay_h).dropna() / 24
    for lang, t in TEXT.items():
        plt.figure(figsize=(7, 4))
        plt.hist(d, bins=np.arange(0, MAX_DELAY_DAYS + 0.5, 0.5), color="#d9480f")
        plt.axvline(HOLDOVER_HOURS / 24, color="k", ls="--", label=t["line"])
        plt.legend(frameon=False)
        plt.xlabel(t["x"])
        plt.ylabel(t["y"])
        plt.title(t["title"])
        plt.tight_layout()
        plt.savefig(os.path.join(out_dir, f"delays_{lang}.png"), dpi=130)
        plt.close()


if __name__ == "__main__":
    fires = pd.read_csv(os.path.join(RESULTS, "fires_matched.csv"))
    draw(fires.delay_h, RESULTS)
    print("ok:", ", ".join(f"delays_{k}.png" for k in TEXT))
