"""Figures for the v1/orig vs v2 SO·JR paired comparison (SUB2–SUB8).

Reads the output of RUN_compare_v1_vs_v2_so_jr.py and writes PNG figures to
``Analysis/Asymmetric/_diagnosis/chest_wrap/SUB8/compare/figures/``:

  - v1_vs_v2_summary.png         : peak scatter, peak-difference box, RMSE, activation RMSE
  - v1_vs_v2_jr_timeseries.png   : L5–S1 joint-reaction magnitude, one representative trial per subject

Example::

    python PLOT_v1_vs_v2_so_jr.py
"""

from __future__ import annotations

import json
import math
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _ts_paths  # noqa: E402,F401

from optimization.ricto_io import read_opensim_storage  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
CMP_DIR = os.path.join(
    REPO_ROOT, "Analysis", "Asymmetric", "_diagnosis", "chest_wrap", "SUB8", "compare",
)
FIG_DIR = os.path.join(CMP_DIR, "figures")
RESULT_JSON = os.path.join(CMP_DIR, "v1_vs_v2_so_jr_SUB2_8.json")

SUB_ORDER = ["SUB2", "SUB3", "SUB4", "SUB5", "SUB6", "SUB7", "SUB8"]
JR_COLS = {
    "fx": "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fx",
    "fy": "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fy",
    "fz": "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fz",
}
COLORS = {
    "SUB2": "#1f77b4", "SUB3": "#ff7f0e", "SUB4": "#2ca02c", "SUB5": "#d62728",
    "SUB6": "#9467bd", "SUB7": "#8c564b", "SUB8": "#e377c2",
}


def _sub_label(sub: str, base_kind: str) -> str:
    return f"{sub}\n({base_kind})"


def _load_trials() -> tuple[list[dict], dict]:
    with open(RESULT_JSON, encoding="utf-8") as f:
        payload = json.load(f)
    trials = [t for t in payload["trials"] if t.get("metrics", {}).get("jr", {}).get("mag")]
    return trials, payload


def _by_sub(trials: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {s: [] for s in SUB_ORDER}
    for t in trials:
        out.setdefault(t["sub"], []).append(t)
    return out


def _finite(vals: list[float]) -> np.ndarray:
    arr = np.array([v for v in vals if v is not None and math.isfinite(v)], dtype=float)
    return arr


def plot_summary(trials: list[dict], payload: dict, out_path: str) -> None:
    by_sub = _by_sub(trials)
    subs = [s for s in SUB_ORDER if by_sub.get(s)]
    base_kind = {s: by_sub[s][0]["base_kind"] for s in subs}

    fig, axes = plt.subplots(2, 2, figsize=(13, 10))

    # (a) paired peak scatter
    ax = axes[0, 0]
    all_vals = []
    for s in subs:
        x = [t["metrics"]["jr"]["mag"]["base_peak_N"] for t in by_sub[s]]
        y = [t["metrics"]["jr"]["mag"]["v2_peak_N"] for t in by_sub[s]]
        ax.scatter(x, y, s=28, alpha=0.8, color=COLORS[s], label=f"{s} ({base_kind[s]})")
        all_vals += x + y
    lo, hi = np.nanmin(all_vals) * 0.97, np.nanmax(all_vals) * 1.03
    ax.plot([lo, hi], [lo, hi], "k--", lw=1, label="identity")
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_xlabel("Baseline (v1 or orig) L5–S1 reaction magnitude peak [N]")
    ax.set_ylabel("v2 L5–S1 reaction magnitude peak [N]")
    ax.set_title("(a) Paired peak L5–S1 reaction, per trial")
    ax.legend(fontsize=8, loc="upper left")

    # (b) peak difference box per subject
    ax = axes[0, 1]
    data = [_finite([t["metrics"]["jr"]["mag"]["peak_diff_pct"] for t in by_sub[s]]) for s in subs]
    bp = ax.boxplot(data, tick_labels=[_sub_label(s, base_kind[s]) for s in subs],
                    showfliers=True, patch_artist=True)
    for patch, s in zip(bp["boxes"], subs):
        patch.set_facecolor(COLORS[s])
        patch.set_alpha(0.35)
    ax.axhline(0, color="k", lw=1, ls="--")
    ax.set_ylabel("Peak difference (v2 − baseline) [%]")
    ax.set_title("(b) Peak L5–S1 reaction difference by subject")
    ax.tick_params(axis="x", labelsize=8)

    # (c) time-series RMSE relative to peak, per subject
    ax = axes[1, 0]
    means = [np.mean(_finite([t["metrics"]["jr"]["mag"]["rmse_pct_peak"] for t in by_sub[s]])) for s in subs]
    maxs = [np.max(_finite([t["metrics"]["jr"]["mag"]["rmse_pct_peak"] for t in by_sub[s]])) for s in subs]
    x = np.arange(len(subs))
    ax.bar(x, means, color=[COLORS[s] for s in subs], alpha=0.7, label="mean")
    ax.scatter(x, maxs, color="k", marker="_", s=300, zorder=3, label="max")
    ax.set_xticks(x)
    ax.set_xticklabels([_sub_label(s, base_kind[s]) for s in subs], fontsize=8)
    ax.set_ylabel("Time-series RMSE / baseline peak [%]")
    ax.set_title("(c) Frame-by-frame L5–S1 reaction RMSE (relative to peak)")
    ax.legend(fontsize=8)

    # (d) muscle activation RMSE per subject
    ax = axes[1, 1]
    keys = [("all_muscles_rmse", "all muscles"), ("chest_muscles_rmse", "chest muscles"),
            ("ld_l45_rmse", "LD_L4/L5")]
    width = 0.27
    for i, (k, lab) in enumerate(keys):
        vals = []
        for s in subs:
            v = _finite([t["metrics"]["so_activation"][k] for t in by_sub[s]
                         if t["metrics"].get("so_activation")])
            vals.append(np.mean(v) if len(v) else np.nan)
        ax.bar(x + (i - 1) * width, vals, width, label=lab)
    ax.set_xticks(x)
    ax.set_xticklabels([_sub_label(s, base_kind[s]) for s in subs], fontsize=8)
    ax.set_ylabel("Activation RMSE (mean per subject)")
    ax.set_title("(d) Static-optimization activation difference")
    ax.legend(fontsize=8)

    pooled = payload.get("overall", {})
    fig.suptitle(
        "v1 / orig vs v2 chest-wrap model — MeasuredEHF SO·JR paired comparison (SUB2–SUB8)\n"
        f"n = {len(trials)} paired trials · pooled peak difference "
        f"{pooled.get('jr_mag_peak_diff_pct_mean', float('nan')):+.2f} ± "
        f"{pooled.get('jr_mag_peak_diff_pct_sd', float('nan')):.2f} %",
        fontsize=12,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    print(f"[fig] {out_path}", flush=True)


def _read_mag(path: str) -> tuple[np.ndarray, np.ndarray] | None:
    if not os.path.isfile(path):
        return None
    df, _ = read_opensim_storage(path)
    cols = [c for c in JR_COLS.values() if c in df.columns]
    if len(cols) != 3:
        return None
    t = df["time" if "time" in df.columns else "Time"].to_numpy(dtype=float)
    xyz = df[cols].to_numpy(dtype=float)
    mag = np.sqrt((xyz ** 2).sum(axis=1))
    keep = np.isfinite(mag) & np.isfinite(t)
    return t[keep], mag[keep]


def _representative(sub_trials: list[dict]) -> dict:
    """Trial whose peak difference is closest to the subject median (typical case)."""
    vals = np.array([t["metrics"]["jr"]["mag"]["peak_diff_pct"] for t in sub_trials], dtype=float)
    med = np.nanmedian(vals)
    idx = int(np.nanargmin(np.abs(vals - med)))
    return sub_trials[idx]


def plot_timeseries(trials: list[dict], out_path: str) -> None:
    by_sub = _by_sub(trials)
    subs = [s for s in SUB_ORDER if by_sub.get(s)]
    n = len(subs)
    ncols = 2
    nrows = math.ceil(n / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(13, 3.6 * nrows), squeeze=False)
    for ax in axes.ravel():
        ax.set_visible(False)

    for ax, s in zip(axes.ravel(), subs):
        ax.set_visible(True)
        t = _representative(by_sub[s])
        base_mag = _read_mag(os.path.join(
            t["jr_base_dir"], f"{t['sub']}_{t['condition']}_{t['segment']}_{t['app']}_JointReaction_ReactionLoads.sto"))
        v2_mag = _read_mag(os.path.join(
            t["jr_v2_dir"], f"{t['sub']}_{t['condition']}_{t['segment']}_{t['app']}_JointReaction_ReactionLoads.sto"))
        if base_mag is None or v2_mag is None:
            ax.set_title(f"{s}: files missing")
            continue
        tb, mb = base_mag
        tv, mv = v2_mag
        ax.plot(tb, mb, color="0.4", lw=1.5, label=f"baseline ({t['base_kind']})")
        ax.plot(tv, mv, color=COLORS[s], lw=1.2, ls="--", label="v2")
        ax.set_title(
            f"{s} · {t['condition']} · {t['segment']} "
            f"(peak diff {t['metrics']['jr']['mag']['peak_diff_pct']:+.2f} %)",
            fontsize=9,
        )
        ax.set_xlabel("Time [s]")
        ax.set_ylabel("L5–S1 reaction magnitude [N]")
        ax.legend(fontsize=8, loc="lower right")

    fig.suptitle(
        "L5–S1 joint-reaction magnitude over the lift: baseline vs v2 (one representative trial per subject)",
        fontsize=12,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    print(f"[fig] {out_path}", flush=True)


def main() -> int:
    os.makedirs(FIG_DIR, exist_ok=True)
    trials, payload = _load_trials()
    print(f"[load] {len(trials)} trials with JR metrics", flush=True)
    plot_summary(trials, payload, os.path.join(FIG_DIR, "v1_vs_v2_summary.png"))
    plot_timeseries(trials, os.path.join(FIG_DIR, "v1_vs_v2_jr_timeseries.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
