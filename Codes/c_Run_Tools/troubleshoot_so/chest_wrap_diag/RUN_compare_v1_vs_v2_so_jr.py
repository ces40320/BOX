"""Stratified paired SO/JR comparison: v1 (or ORIG for SUB3/4/6) vs v2 across SUB2-SUB8.

Selects 12 balanced trials per subject (4 lifting conditions x 3 sections AB/BC/CA,
middle cycle each; total n=84 paired trials across SUB2-SUB8):
  - SUB2, SUB5, SUB7, SUB8: baseline = v1 (SO already exists in
    SO_MeasuredEHF/troubleshoot_so/chest_wrap_geometry_fitting/; runs v1 JR there)
  - SUB3, SUB4, SUB6: baseline = ORIG canonical SO_MeasuredEHF & JR_MeasuredEHF
  - All SUB2-SUB8: runs v2 SO & JR in
    (SO|JR)_MeasuredEHF/troubleshoot_so/chest_wrap_geometry_fitting_v2/

Writes paired comparison JSON, CSV, and Markdown summary to:
  Analysis/Asymmetric/_diagnosis/chest_wrap/SUB8/compare/
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import glob
import json
import os
import sys
import time
from typing import Any

import numpy as np
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _ts_paths  # noqa: E402,F401

from PATH_RULE import TROUBLESHOOT_SO_DIRNAME, ConditionPaths, ResultPaths  # noqa: E402
from opensim_pipeline_handlers import (  # noqa: E402
    prepare_jr_setup,
    prepare_so_setup,
    run_jr,
    run_so,
)
from optimization.ricto_io import read_opensim_storage  # noqa: E402

SUBJECTS = [
    ("SUB2", "260512_KCH", "v1"),
    ("SUB3", "260519_SHY", "orig"),
    ("SUB4", "260519_KMJ", "orig"),
    ("SUB5", "260521_JSY", "v1"),
    ("SUB6", "260521_KJA", "orig"),
    ("SUB7", "260526_PJH", "v1"),
    ("SUB8", "260526_PJM", "v1"),
]

JR_COLS = {
    "fx": "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fx",
    "fy": "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fy",
    "fz": "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fz",
}


def _select_stratified_trials(sub: str, namecode: str, base_kind: str) -> list[dict[str, Any]]:
    rp = ResultPaths(namecode)
    selected: list[dict[str, Any]] = []
    subj_dir = os.path.dirname(rp.model_dir)
    cond_dirs = sorted(
        d for d in glob.glob(os.path.join(subj_dir, "*"))
        if os.path.isdir(d) and os.path.basename(d) != "Model_osim"
    )
    for cdir in cond_dirs:
        cond = os.path.basename(cdir)
        cp = ConditionPaths(rp, cond)
        for sec in ("AB", "BC", "CA"):
            mots = sorted(glob.glob(os.path.join(cdir, sec, "IK", "*.mot")))
            if not mots:
                continue
            # Pick middle cycle whose baseline SO (and JR for orig) exists
            candidates = []
            for m in mots:
                bn = os.path.basename(m)
                # SUBn_<cond>_<seg>_IK.mot -> seg
                parts = bn.replace("_IK.mot", "").split("_")
                seg = parts[-1]
                so_canon = cp.so_dir(sec, "MeasuredEHF")
                jr_canon = cp.jr_dir(sec, "MeasuredEHF")
                if base_kind == "orig":
                    so_base_dir = so_canon
                    jr_base_dir = jr_canon
                else:
                    so_base_dir = os.path.join(so_canon, TROUBLESHOOT_SO_DIRNAME, "chest_wrap_geometry_fitting")
                    jr_base_dir = os.path.join(jr_canon, TROUBLESHOOT_SO_DIRNAME, "chest_wrap_geometry_fitting")
                so_f = os.path.join(so_base_dir, f"{sub}_{cond}_{seg}_MeasuredEHF_StaticOptimization_force.sto")
                if not os.path.isfile(so_f):
                    continue
                if base_kind == "orig":
                    jr_f = os.path.join(jr_base_dir, f"{sub}_{cond}_{seg}_MeasuredEHF_JointReaction_ReactionLoads.sto")
                    if not os.path.isfile(jr_f):
                        continue
                candidates.append({
                    "sub": sub,
                    "namecode": namecode,
                    "base_kind": base_kind,
                    "condition": cond,
                    "section": sec,
                    "segment": seg,
                    "app": "MeasuredEHF",
                    "so_base_dir": so_base_dir,
                    "jr_base_dir": jr_base_dir,
                    "so_v2_dir": os.path.join(so_canon, TROUBLESHOOT_SO_DIRNAME, "chest_wrap_geometry_fitting_v2"),
                    "jr_v2_dir": os.path.join(jr_canon, TROUBLESHOOT_SO_DIRNAME, "chest_wrap_geometry_fitting_v2"),
                    "model_v1": os.path.join(rp.model_dir, f"{sub}_ChestFix.osim"),
                    "model_v2": os.path.join(rp.model_dir, TROUBLESHOOT_SO_DIRNAME, "chest_wrap_geometry_fitting", f"{sub}_ChestFix_v2.osim"),
                })
            if candidates:
                selected.append(candidates[len(candidates) // 2])
    return selected


def _run_one_pair(task: tuple[dict[str, Any], float]) -> dict[str, Any]:
    case, timeout_s = task
    rp = ResultPaths(case["namecode"])
    cp = ConditionPaths(rp, case["condition"])
    sub, cond, seg, app = case["sub"], case["condition"], case["segment"], case["app"]
    status = {"v1_jr": "existing", "v2_so": "ok", "v2_jr": "ok"}

    # 1. Ensure baseline JR exists (for v1 subjects)
    base_jr_path = os.path.join(
        case["jr_base_dir"], f"{sub}_{cond}_{seg}_{app}_JointReaction_ReactionLoads.sto",
    )
    if case["base_kind"] == "v1" and not os.path.isfile(base_jr_path):
        os.makedirs(case["jr_base_dir"], exist_ok=True)
        try:
            prepare_jr_setup(
                cp=cp, rp=rp, seg=seg, app=app,
                model_path=case["model_v1"],
                results_dir=case["jr_base_dir"],
                so_results_dir=case["so_base_dir"],
            )
            run_jr(
                cp=cp, rp=rp, seg=seg, app=app, timeout_s=timeout_s,
                model_path=case["model_v1"], results_dir=case["jr_base_dir"],
            )
            status["v1_jr"] = "ok"
        except Exception as exc:  # noqa: BLE001
            status["v1_jr"] = f"fail: {exc}"

    # 2. Run v2 SO (skip if already computed)
    v2_so_path = os.path.join(
        case["so_v2_dir"], f"{sub}_{cond}_{seg}_{app}_StaticOptimization_force.sto",
    )
    if not os.path.isfile(v2_so_path):
        os.makedirs(case["so_v2_dir"], exist_ok=True)
        try:
            prepare_so_setup(
                cp=cp, rp=rp, seg=seg, app=app,
                model_path=case["model_v2"], results_dir=case["so_v2_dir"],
            )
            run_so(
                cp=cp, rp=rp, seg=seg, app=app, timeout_s=timeout_s,
                model_path=case["model_v2"], results_dir=case["so_v2_dir"],
            )
        except Exception as exc:  # noqa: BLE001
            status["v2_so"] = f"fail: {exc}"
            status["v2_jr"] = "skipped"
            return {**case, "status": status}
    else:
        status["v2_so"] = "existing"

    # 3. Run v2 JR (skip if already computed)
    v2_jr_path = os.path.join(
        case["jr_v2_dir"], f"{sub}_{cond}_{seg}_{app}_JointReaction_ReactionLoads.sto",
    )
    if not os.path.isfile(v2_jr_path):
        os.makedirs(case["jr_v2_dir"], exist_ok=True)
        try:
            prepare_jr_setup(
                cp=cp, rp=rp, seg=seg, app=app,
                model_path=case["model_v2"],
                results_dir=case["jr_v2_dir"],
                so_results_dir=case["so_v2_dir"],
            )
            run_jr(
                cp=cp, rp=rp, seg=seg, app=app, timeout_s=timeout_s,
                model_path=case["model_v2"], results_dir=case["jr_v2_dir"],
            )
        except Exception as exc:  # noqa: BLE001
            status["v2_jr"] = f"fail: {exc}"
    else:
        status["v2_jr"] = "existing"

    metrics = _compare_pair_files(case)
    return {**case, "status": status, "metrics": metrics}


def _align_df(df1, df2):
    t1 = df1["time" if "time" in df1.columns else "Time"].to_numpy(dtype=float)
    t2 = df2["time" if "time" in df2.columns else "Time"].to_numpy(dtype=float)
    n = min(len(t1), len(t2))
    return df1.iloc[:n], df2.iloc[:n]


def _compare_pair_files(case: dict[str, Any]) -> dict[str, Any]:
    sub, cond, seg, app = case["sub"], case["condition"], case["segment"], case["app"]
    out: dict[str, Any] = {}

    # JR comparison
    jr1_p = os.path.join(case["jr_base_dir"], f"{sub}_{cond}_{seg}_{app}_JointReaction_ReactionLoads.sto")
    jr2_p = os.path.join(case["jr_v2_dir"], f"{sub}_{cond}_{seg}_{app}_JointReaction_ReactionLoads.sto")
    if os.path.isfile(jr1_p) and os.path.isfile(jr2_p):
        df1, _ = read_opensim_storage(jr1_p)
        df2, _ = read_opensim_storage(jr2_p)
        df1, df2 = _align_df(df1, df2)
        # Drop frames where either side has non-finite JR values (e.g. a single
        # NaN frame in an orig baseline file); same frames removed from both sides.
        jr_cols_present = [c for c in JR_COLS.values() if c in df1.columns and c in df2.columns]
        keep = (
            np.isfinite(df1[jr_cols_present].to_numpy(dtype=float)).all(axis=1)
            & np.isfinite(df2[jr_cols_present].to_numpy(dtype=float)).all(axis=1)
        )
        jr_m: dict[str, Any] = {"n_dropped_nonfinite_frames": int((~keep).sum())}
        df1, df2 = df1[keep], df2[keep]
        vecs1, vecs2 = [], []
        for k, col in JR_COLS.items():
            if col in df1.columns and col in df2.columns:
                a = df1[col].to_numpy(dtype=float)
                b = df2[col].to_numpy(dtype=float)
                vecs1.append(a)
                vecs2.append(b)
                pk1 = float(np.max(np.abs(a)))
                pk2 = float(np.max(np.abs(b)))
                rmse = float(np.sqrt(np.mean((b - a) ** 2)))
                jr_m[k] = {
                    "base_peak_N": round(pk1, 2),
                    "v2_peak_N": round(pk2, 2),
                    "peak_diff_N": round(pk2 - pk1, 2),
                    "peak_diff_pct": round(100.0 * (pk2 - pk1) / max(pk1, 1e-6), 3),
                    "rmse_N": round(rmse, 2),
                    "rmse_pct_peak": round(100.0 * rmse / max(pk1, 1e-6), 3),
                }
        if len(vecs1) == 3:
            m1 = np.sqrt(vecs1[0] ** 2 + vecs1[1] ** 2 + vecs1[2] ** 2)
            m2 = np.sqrt(vecs2[0] ** 2 + vecs2[1] ** 2 + vecs2[2] ** 2)
            pk1, pk2 = float(np.max(m1)), float(np.max(m2))
            rmse = float(np.sqrt(np.mean((m2 - m1) ** 2)))
            jr_m["mag"] = {
                "base_peak_N": round(pk1, 2),
                "v2_peak_N": round(pk2, 2),
                "peak_diff_N": round(pk2 - pk1, 2),
                "peak_diff_pct": round(100.0 * (pk2 - pk1) / max(pk1, 1e-6), 3),
                "rmse_N": round(rmse, 2),
                "rmse_pct_peak": round(100.0 * rmse / max(pk1, 1e-6), 3),
            }
        out["jr"] = jr_m

    # SO activation comparison
    act1_p = os.path.join(case["so_base_dir"], f"{sub}_{cond}_{seg}_{app}_StaticOptimization_activation.sto")
    act2_p = os.path.join(case["so_v2_dir"], f"{sub}_{cond}_{seg}_{app}_StaticOptimization_activation.sto")
    if os.path.isfile(act1_p) and os.path.isfile(act2_p):
        df1, _ = read_opensim_storage(act1_p)
        df2, _ = read_opensim_storage(act2_p)
        df1, df2 = _align_df(df1, df2)
        common = [c for c in df1.columns if c in df2.columns and c.lower() != "time"]
        mus_cols = [c for c in common if not c.startswith("reserve_") and not c.startswith("FX") and not c.startswith("FY") and not c.startswith("FZ") and not c.startswith("MX") and not c.startswith("MY") and not c.startswith("MZ")]
        chest_cols = [c for c in mus_cols if c.startswith("LD_") or c.startswith("LTpT_") or c.startswith("IL_R")]
        ld_l45_cols = [c for c in mus_cols if c.startswith("LD_L4") or c.startswith("LD_L5")]

        def _act_rmse(cols):
            if not cols:
                return None
            a = df1[cols].to_numpy(dtype=float)
            b = df2[cols].to_numpy(dtype=float)
            return round(float(np.sqrt(np.mean((b - a) ** 2))), 5)

        out["so_activation"] = {
            "all_muscles_rmse": _act_rmse(mus_cols),
            "chest_muscles_rmse": _act_rmse(chest_cols),
            "ld_l45_rmse": _act_rmse(ld_l45_cols),
        }

    return out


def _summarize_and_write(results: list[dict[str, Any]], out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    valid = [r for r in results if r.get("metrics", {}).get("jr", {}).get("mag")]

    def _agg(sub_rows):
        if not sub_rows:
            return {}
        mag_pct = np.array([r["metrics"]["jr"]["mag"]["peak_diff_pct"] for r in sub_rows])
        mag_rmse_pct = np.array([r["metrics"]["jr"]["mag"]["rmse_pct_peak"] for r in sub_rows])
        fy_pct = np.array([r["metrics"]["jr"]["fy"]["peak_diff_pct"] for r in sub_rows])
        fy_rmse_pct = np.array([r["metrics"]["jr"]["fy"]["rmse_pct_peak"] for r in sub_rows])
        fx_rmse_pct = np.array([r["metrics"]["jr"]["fx"]["rmse_pct_peak"] for r in sub_rows])
        act_all = np.array([r["metrics"]["so_activation"]["all_muscles_rmse"] for r in sub_rows if r["metrics"].get("so_activation")])
        act_chest = np.array([r["metrics"]["so_activation"]["chest_muscles_rmse"] for r in sub_rows if r["metrics"].get("so_activation")])
        act_ld = np.array([r["metrics"]["so_activation"]["ld_l45_rmse"] for r in sub_rows if r["metrics"].get("so_activation")])
        base_n = np.array([r["metrics"]["jr"]["mag"]["base_peak_N"] for r in sub_rows], dtype=float)
        pdiff_n = np.array([r["metrics"]["jr"]["mag"]["peak_diff_N"] for r in sub_rows], dtype=float)
        rmse_n = np.array([r["metrics"]["jr"]["mag"]["rmse_N"] for r in sub_rows], dtype=float)
        t_stat, p_val = stats.ttest_1samp(mag_pct, 0.0) if len(mag_pct) >= 2 else (np.nan, np.nan)
        return {
            "n": len(sub_rows),
            "jr_mag_base_peak_N_mean": round(float(np.mean(base_n)), 1),
            "jr_mag_peak_diff_N_mean": round(float(np.mean(pdiff_n)), 2),
            "jr_mag_peak_diff_N_sd": round(float(np.std(pdiff_n, ddof=1)) if len(pdiff_n) > 1 else 0.0, 2),
            "jr_mag_peak_diff_N_max_abs": round(float(np.max(np.abs(pdiff_n))), 2),
            "jr_mag_rmse_N_mean": round(float(np.mean(rmse_n)), 2),
            "jr_mag_rmse_N_max": round(float(np.max(rmse_n)), 2),
            "jr_mag_peak_diff_pct_mean": round(float(np.mean(mag_pct)), 3),
            "jr_mag_peak_diff_pct_sd": round(float(np.std(mag_pct, ddof=1)) if len(mag_pct) > 1 else 0.0, 3),
            "jr_mag_peak_diff_pct_max_abs": round(float(np.max(np.abs(mag_pct))), 3),
            "jr_mag_rmse_pct_mean": round(float(np.mean(mag_rmse_pct)), 3),
            "jr_mag_rmse_pct_max": round(float(np.max(mag_rmse_pct)), 3),
            "jr_fy_peak_diff_pct_mean": round(float(np.mean(fy_pct)), 3),
            "jr_fy_rmse_pct_mean": round(float(np.mean(fy_rmse_pct)), 3),
            "jr_fx_rmse_pct_mean": round(float(np.mean(fx_rmse_pct)), 3),
            "jr_mag_ttest_p": round(float(p_val), 5) if np.isfinite(p_val) else None,
            "so_act_all_rmse_mean": round(float(np.mean(act_all)), 5) if len(act_all) else None,
            "so_act_chest_rmse_mean": round(float(np.mean(act_chest)), 5) if len(act_chest) else None,
            "so_act_ld_l45_rmse_mean": round(float(np.mean(act_ld)), 5) if len(act_ld) else None,
        }

    per_sub = {}
    for sub, nc, bk in SUBJECTS:
        rows = [r for r in valid if r["sub"] == sub]
        per_sub[sub] = {"namecode": nc, "base_kind": bk, **_agg(rows)}
    overall = _agg(valid)

    payload = {
        "n_selected": len(results),
        "n_valid_pairs": len(valid),
        "definitions": {
            "jr_mag": "L5-S1 joint reaction magnitude per frame = sqrt(fx^2 + fy^2 + fz^2); peak = max over frames",
            "peak_diff_N": "v2_peak_N - base_peak_N (per trial)",
            "peak_diff_pct": "100 * (v2_peak_N - base_peak_N) / base_peak_N (per trial); subject/pooled values are the mean of per-trial percentages",
            "rmse_N": "RMSE of the magnitude time series, v2 vs baseline, after dropping non-finite frames",
            "rmse_pct_peak": "100 * rmse_N / base_peak_N (per trial)",
            "base": "v1 for SUB2/5/7/8, ORIG for SUB3/4/6",
        },
        "overall": overall,
        "per_subject": per_sub,
        "trials": results,
    }
    json_path = os.path.join(out_dir, "v1_vs_v2_so_jr_SUB2_8.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    csv_path = os.path.join(out_dir, "v1_vs_v2_so_jr_SUB2_8_summary.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "sub", "base_kind", "condition", "section", "segment",
            "jr_mag_base_peak_N", "jr_mag_v2_peak_N", "jr_mag_peak_diff_pct", "jr_mag_rmse_pct",
            "jr_fy_peak_diff_pct", "jr_fy_rmse_pct", "jr_fx_rmse_pct",
            "so_act_all_rmse", "so_act_chest_rmse", "so_act_ld_l45_rmse",
            "status_v1_jr", "status_v2_so", "status_v2_jr",
        ])
        for r in results:
            jr = r.get("metrics", {}).get("jr", {})
            so = r.get("metrics", {}).get("so_activation", {})
            st = r.get("status", {})
            w.writerow([
                r["sub"], r["base_kind"], r["condition"], r["section"], r["segment"],
                jr.get("mag", {}).get("base_peak_N", ""),
                jr.get("mag", {}).get("v2_peak_N", ""),
                jr.get("mag", {}).get("peak_diff_pct", ""),
                jr.get("mag", {}).get("rmse_pct_peak", ""),
                jr.get("fy", {}).get("peak_diff_pct", ""),
                jr.get("fy", {}).get("rmse_pct_peak", ""),
                jr.get("fx", {}).get("rmse_pct_peak", ""),
                so.get("all_muscles_rmse", ""),
                so.get("chest_muscles_rmse", ""),
                so.get("ld_l45_rmse", ""),
                st.get("v1_jr", ""), st.get("v2_so", ""), st.get("v2_jr", ""),
            ])

    md_lines = [
        "# v1 (or ORIG) vs v2 SO·JR Paired Sampling Comparison (SUB2–SUB8)",
        "",
        f"- **샘플링 설계**: 피험자당 12 trials (4개 리프팅 조건 × 3개 구간 AB/BC/CA 중간 사이클 층화 추출) × 7명 = **총 {len(results)} paired trials** (유효 쌍 {len(valid)}건)",
        "- **비교 기준**: SUB2·5·7·8은 `v1` vs `v2`, SUB3·4·6은 `ORIG(기본 스케일)` vs `v2`",
        "",
        "## 1. 피험자별 및 전체 요약",
        "",
        "| 피험자 | 기준 | n | L5–S1 합력 Peak 차이 평균±SD (%) | 최대 절대 Peak 차이 (%) | L5–S1 합력 시계열 RMSE (%Peak) | L5–S1 압축력(Fy) RMSE (%Peak) | 전체 근육 활성도 RMSE | Chest 근육 활성도 RMSE | LD_L4/L5 활성도 RMSE |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sub, _, _ in SUBJECTS:
        s = per_sub[sub]
        if not s.get("n"):
            continue
        md_lines.append(
            f"| **{sub}** | {s['base_kind']} | {s['n']} | "
            f"{s['jr_mag_peak_diff_pct_mean']:+.2f} ± {s['jr_mag_peak_diff_pct_sd']:.2f} | "
            f"{s['jr_mag_peak_diff_pct_max_abs']:.2f} | "
            f"{s['jr_mag_rmse_pct_mean']:.2f} (max {s['jr_mag_rmse_pct_max']:.2f}) | "
            f"{s['jr_fy_rmse_pct_mean']:.2f} | "
            f"{s['so_act_all_rmse_mean']:.4f} | "
            f"{s['so_act_chest_rmse_mean']:.4f} | "
            f"{s['so_act_ld_l45_rmse_mean']:.4f} |"
        )
    if overall.get("n"):
        s = overall
        md_lines.append(
            f"| **전체 (Pooled)** | v1/orig | **{s['n']}** | "
            f"**{s['jr_mag_peak_diff_pct_mean']:+.2f} ± {s['jr_mag_peak_diff_pct_sd']:.2f}** (p={s['jr_mag_ttest_p']}) | "
            f"**{s['jr_mag_peak_diff_pct_max_abs']:.2f}** | "
            f"**{s['jr_mag_rmse_pct_mean']:.2f}** (max {s['jr_mag_rmse_pct_max']:.2f}) | "
            f"**{s['jr_fy_rmse_pct_mean']:.2f}** | "
            f"**{s['so_act_all_rmse_mean']:.4f}** | "
            f"**{s['so_act_chest_rmse_mean']:.4f}** | "
            f"**{s['so_act_ld_l45_rmse_mean']:.4f}** |"
        )
    md_path = os.path.join(out_dir, "v1_vs_v2_so_jr_SUB2_8_report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"[DONE] wrote {json_path}, {csv_path}, {md_path}", flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers", type=int, default=12)
    p.add_argument("--timeout", type=float, default=1800.0)
    args = p.parse_args()

    all_cases: list[dict[str, Any]] = []
    for sub, nc, bk in SUBJECTS:
        cs = _select_stratified_trials(sub, nc, bk)
        print(f"[select] {sub} ({bk}): {len(cs)} trials", flush=True)
        all_cases.extend(cs)

    t0 = time.time()
    total = len(all_cases)
    results: list[dict[str, Any]] = []
    done = 0
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(_run_one_pair, (c, args.timeout)): c for c in all_cases}
        for fut in as_completed(futs):
            res = fut.result()
            results.append(res)
            done += 1
            jr_pct = res.get("metrics", {}).get("jr", {}).get("mag", {}).get("peak_diff_pct", "?")
            print(
                f"[pair] [{done}/{total}] {res['sub']} {res['condition']}_{res['segment']} "
                f"status={res['status']} jr_mag_peak_diff={jr_pct}% ({time.time()-t0:.0f}s)",
                flush=True,
            )

    out_dir = os.path.join("Analysis", "Asymmetric", "_diagnosis", "chest_wrap", "SUB8", "compare")
    _summarize_and_write(results, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
