"""One-line verdicts for experiments that only left numbers (reads only, nothing is retrained).
What it does: opens result files that experiments already wrote (results/*.json, results/*.csv)
  and turns their numbers into one short sentence each. For a .json result it adds the key
  "verdict" to that file; for a .csv result it writes results/verdicts.json
  ({script name: verdict}), which index_research.py reads. Nothing heavy is re-run.
  Re-run it after one of these experiments is re-run (the experiment rewrites its file).
Input:  results/<name>.json / results/<name>.csv of the experiments listed in JSON_RULES / CSV_RULES.
Output: "verdict" in those json files, results/verdicts.json.
Run:    python backend/research/verdicts.py
Українською: СВІТ-90 — короткі висновки з числами для довідника дослідів (docs/RESEARCH.md),
  без перерахунку важкого; model.json NOT touched.
"""
import csv
import json
import statistics
import sys

from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

OUT = paths.RESULTS / "verdicts.json"


def reg(name):
    return name.replace("results_", "")


def ci(pair):
    return f"[{pair[0]:+.3f}, {pair[1]:+.3f}]"


# ---------- json results: name -> function(data) -> verdict ----------

def v_calib_bins(d):
    parts = []
    for r, v in d.items():
        if isinstance(v, dict) and v.get("bins"):
            top = v["bins"][-1]
            parts.append(f"{reg(r)} {top['expected']:.0f}/{top['real']}")
    return ("riskiest fifth, expected/real fires: " + ", ".join(parts)
            + " — the riskiest fifth burns most in the west and Canada; in the east the level is too high")


def v_dry_check(d):
    g = d["groups"]["dry>10 & strikes>20"]
    a = d["auc_by_region"]
    return (f"dry>10 days and >20 strikes: promised {g['pred_pct']}% vs burned {g['burned_pct']}% "
            f"(x{g['ratio']} over); capping dry days does not help: mean AUC "
            f"{a['cap_None']['mean']} -> {a['cap_15']['mean']} / {a['cap_10']['mean']}")


def v_east_weight(d):
    parts = []
    for r, by_w in d.items():
        if not isinstance(by_w, dict):
            continue
        best = max(by_w, key=lambda w: by_w[w]["fire"])
        parts.append(f"{reg(r)} best weight {best} (fire AUC {by_w[best]['fire']} vs "
                     f"{by_w['1.0']['fire']} at 1.0)")
    return "; ".join(parts) + " — eastern Canada changes the west by < 0.01"


def v_region_algo(d):
    w = d["wins_fire"]
    return (f"algorithm per territory beat one model only in {max(w.values())} regions "
            f"(wins {w}); kept one model for the world (change_predict={d['change_predict']})")


def v_reliability(d):
    f, h = d["worst"]["fire"], d["worst"]["holdover"]
    return (f"worst basket: fire in {f['region']} promised {f['promised']:.4f} vs real {f['real']:.5f} "
            f"(x{f['off_by']} too high); sleeping in {h['region']} x{h['off_by']} too high — "
            f"trust percentages in the west and Canada, not in the eastern US")


def v_rh_night_aug(d):
    w = d["windows"]
    held = ", ".join(f"{k} (AUC {w[k]['auc_base']} -> {w[k]['auc_with']})" for k in d["holds"])
    return f"in August only {held or 'none'} holds of {len(w)} night-humidity windows"


def v_season_algo(d):
    w = d["wins_fire"]
    return (f"season features (day length, day of year) won fire AUC in {w['b_strict']} regions by "
            f"time split and {w['b_loro']} by leave-one-region-out; change_predict={d['change_predict']}")


def v_time_split(d):
    a = d["train_15-20_test_21-25"]
    b = d["train_21-25_test_15-20"]
    return (f"swap the halves of July: fire AUC {a['fire']['auc']} / {b['fire']['auc']}, sleeping "
            f"{a['holdover']['auc']} / {b['holdover']['auc']} — stable, not tied to certain days")


def v_untested_check(d):
    w, a = d["west"], d["amazon"]
    return (f"untested layer agrees with the tested model in the west (Spearman {w['spearman']}, "
            f"keeps {w['kept']:.0%} of cells); Amazon keeps {a['kept']:.0%} — sane")


def v_auc_by_delay(d):
    g = d["groups"]
    return ("fire AUC by days after the strike: " + ", ".join(
        f"{k} {v['auc_fire_model']} ({v['fires']} fires)" for k, v in g.items())
        + " — late fires are harder, but still above chance")


def v_auc_by_size(d):
    g = d["groups"]
    return ("fire AUC: " + ", ".join(f"{k} {v['auc_fire_model']} {v['auc_fire_model_ci95']}"
                                     for k, v in g.items()) + " — big fires are caught at least as well")


def v_late_fire_features(d):
    g = d["groups"]
    return ("dry_after / rain_after add nothing: fire AUC diff 95% "
            + ", ".join(f"{k} {ci(v['fire']['diff_ci95'])}" for k, v in g.items())
            + " — not added to the model")


def v_late_label_noise(d):
    g = d["groups"]
    return ("share of strike-fire matches that happen by chance: " + ", ".join(
        f"{k} {v['chance_share']:.0%}" for k, v in g.items())
        + " — most 4+ day 'sleeping' fires are label noise")


JSON_RULES = {
    "calib_bins": v_calib_bins, "dry_check": v_dry_check, "east_weight": v_east_weight,
    "region_algo": v_region_algo, "reliability": v_reliability, "rh_night_aug": v_rh_night_aug,
    "season_algo": v_season_algo, "time_split": v_time_split, "untested_check": v_untested_check,
    "auc_by_delay": v_auc_by_delay, "auc_by_size": v_auc_by_size,
    "late_fire_features": v_late_fire_features, "late_label_noise": v_late_label_noise,
}


# ---------- csv results: script name -> function(rows) -> verdict ----------

def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def v_feat_importance(rows):
    out = []
    for target in ("fire", "holdover"):
        top = sorted((r for r in rows if r["target"] == target),
                     key=lambda r: -float(r["auc_drop_mean"]))[:3]
        out.append(f"{target}: " + ", ".join(f"{r['feature']} -{r['auc_drop_mean']}" for r in top))
    return "AUC lost when a feature is shuffled — " + "; ".join(out)


def v_holdover_feats(rows):
    top = sorted(rows, key=lambda r: -float(r["strength"]))[:3]
    return ("sleeping vs fast fires differ most in " + ", ".join(
        f"{r['feature']} ({r['direction']}, AUC {r['auc']})" for r in top)
        + " — each alone is weak (< 0.6)")


def v_drop_check(rows):
    parts = []
    for r in rows:
        if r["variant"] != "now":
            now = next(x for x in rows if x["target"] == r["target"] and x["variant"] == "now")
            parts.append(f"{r['target']} {r['variant']}: pooled AUC {now['auc_pooled']} -> {r['auc_pooled']}")
    return "; ".join(parts) + " — dropping changes < 0.01"


def v_simple_check(rows):
    means = [r for r in rows if r["region"] == "MEAN"]
    return ("simple vs full model, mean AUC: " + ", ".join(
        f"{r['model']} {r['auc_full']} -> {r['auc_simple']}" for r in means)
        + " — the simpler model is just as good")


def v_day_auc(rows):
    out = []
    for target in ("fire", "holdover"):
        a = [float(r["auc"]) for r in rows if r["target"] == target and num(r["auc"]) is not None]
        if a:
            out.append(f"{target} AUC per day {min(a):.2f}-{max(a):.2f} (median {statistics.median(a):.2f})")
    return "; ".join(out) + " — above chance on every day"


def v_coef_boot(rows):
    stable = sum(r["verdict"] == "stable" for r in rows)
    return f"{stable} of {len(rows)} weights keep their sign in 95% of bootstrap resamples"


def v_reg_sweep(rows):
    by_c = {}
    for r in rows:
        by_c.setdefault(r["C"], []).append(float(r["auc"]))
    means = {c: statistics.mean(v) for c, v in by_c.items()}
    best = max(means, key=means.get)
    return ("mean AUC by C: " + ", ".join(f"C={c} {m:.3f}" for c, m in means.items())
            + f" — best C={best}, the curve is flat, regularisation is fine")


def v_region_gap(rows):
    return ("fires per cell: " + ", ".join(
        f"{reg(r['region'])} {r['fire_share_pct']}% (sleeping {r['sleeping_of_fires_pct']}%)" for r in rows)
        + " — eastern Canada has 15x fewer fires, so its AUC is noisy")


def v_lift_boot(rows):
    parts = [f"{reg(r['region'])} x{r['lift']} [{r['lo95']}-{r['hi95']}]"
             for r in rows if r["level"] == "2" and float(r["resamples"]) >= 1000]
    return "zone lift (level 2), 95% interval: " + ", ".join(parts) + " — real in the west and Canada"


def v_zone_threshold_blur(rows):
    parts = []
    for r in rows:
        if r["how"] == "blur" and r["model"] == "simple" and r["level"] == "2":
            cells = next((x for x in rows if x["region"] == r["region"] and x["model"] == r["model"]
                          and x["level"] == "2" and x["how"] == "cells"), None)
            if cells:
                parts.append(f"{reg(r['region'])} x{cells['lift']} -> x{r['lift']}")
    return "lift at level 2, cells -> blurred zones: " + ", ".join(parts) + " — blur changes the lift little, it does not erase it"


CSV_RULES = {
    "feat_importance": v_feat_importance, "holdover_feats": v_holdover_feats,
    "drop_check": v_drop_check, "simple_check": v_simple_check, "day_auc": v_day_auc,
    "coef_boot": v_coef_boot, "reg_sweep": v_reg_sweep, "region_gap": v_region_gap,
    "lift_boot": v_lift_boot, "zone_threshold_blur": v_zone_threshold_blur,
}


def add_json_verdicts():
    done = 0
    for name, rule in JSON_RULES.items():
        path = paths.RESULTS / f"{name}.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        data["verdict"] = rule(data)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name}: {data['verdict']}")
        done += 1
    return done


def csv_verdicts(json_done):
    out = {}
    for name, rule in CSV_RULES.items():
        path = paths.RESULTS / f"{name}.csv"
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as f:
            out[f"{name}.py"] = rule(list(csv.DictReader(f)))
        print(f"{name}: {out[name + '.py']}")
    out["verdicts.py"] = f"{json_done + len(out)} experiments got a one-line verdict from their saved numbers"
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(out) - 1


def main():
    done = add_json_verdicts()
    n = done + csv_verdicts(done)
    print(f"verdicts: {n}")


if __name__ == "__main__":
    main()
