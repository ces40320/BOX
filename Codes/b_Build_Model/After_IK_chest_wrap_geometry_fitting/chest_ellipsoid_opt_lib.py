"""Approach A: optimize Chest_l / Chest_r ellipsoid parameters (subject-level).

Variables (left/right symmetric): radii×3, translation×3 (z mirrored),
rotation×3, optional quadrant. Objective = jump penalty + good-frame
length/MA RMSE + smoothness + parameter deviation.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from wrap_detect_lib import (
    CHEST_WRAP_NAMES,
    JUMP_DL_M,
    _apply_ik_row,
    import_opensim,
    list_chest_path_muscles,
)
from chest_diag_lib import (
    L5S1_COORDS,
    chest_out_dir,
    get_chest_ellipsoid_params,
    length_jump_count,
    numerical_moment_arms,
    rmse,
    write_json,
)

# Relative bounds vs baseline.
RADII_FRAC = 0.30
TRANS_FRAC = 0.30
ROT_ABS_RAD = 0.30
ENDPOINT_CLEARANCE_M = 0.005

W_JUMP = 1e3
OPT_JUMP_DL_M = 0.010  # 10 mm single-step jump threshold (catches wrap on/off)
PENETRATION_F_MARGIN = 1.02  # require (x/a)^2 + (y/b)^2 + (z/c)^2 >= 1.02 for all path points
W_PEN_HARD = 1e4  # penalty per path-point frame inside ellipsoid (f < 1.0)
W_PEN_MARGIN = 5e3  # smooth penalty for margin violation (1.0 <= f < 1.02)
W_LENGTH = 1e2
W_MA = 50.0
W_SMOOTH = 10.0
W_PARAM = 1.0

QUADRANT_CHOICES = ("keep", "z", "-z", "all")


@dataclass
class EllipsoidParamVec:
    """Packed symmetric parameters relative to baseline right wrap."""

    radii_scale: np.ndarray  # (3,) multiplicative
    translation_delta: np.ndarray  # (3,) added to right; z mirrored on left
    rotation_delta: np.ndarray  # (3,)
    quadrant_mode: str = "keep"  # keep | z | -z | all

    def to_list(self) -> list[float]:
        q = {"keep": 0.0, "z": 1.0, "-z": 2.0, "all": 3.0}[self.quadrant_mode]
        return (
            self.radii_scale.tolist()
            + self.translation_delta.tolist()
            + self.rotation_delta.tolist()
            + [q]
        )

    @staticmethod
    def from_list(x: Sequence[float]) -> "EllipsoidParamVec":
        x = list(map(float, x))
        qi = int(round(x[9])) if len(x) > 9 else 0
        qi = max(0, min(3, qi))
        return EllipsoidParamVec(
            radii_scale=np.array(x[0:3], dtype=float),
            translation_delta=np.array(x[3:6], dtype=float),
            rotation_delta=np.array(x[6:9], dtype=float),
            quadrant_mode=QUADRANT_CHOICES[qi],
        )

    @staticmethod
    def identity() -> "EllipsoidParamVec":
        return EllipsoidParamVec(
            radii_scale=np.ones(3),
            translation_delta=np.zeros(3),
            rotation_delta=np.zeros(3),
            quadrant_mode="keep",
        )


def _set_vec3(obj_set, values: Sequence[float]) -> None:
    import opensim as osim
    obj_set(osim.Vec3(float(values[0]), float(values[1]), float(values[2])))


def apply_ellipsoid_params(
    osim,
    model,
    baseline: dict[str, dict[str, Any]],
    params: EllipsoidParamVec,
) -> None:
    """Mutate Chest_r / Chest_l on ``model`` from baseline + params."""
    for wn in CHEST_WRAP_NAMES:
        if wn not in baseline:
            continue
        base = baseline[wn]
        body = model.updBodySet().get(base["body"])
        wset = body.upd_WrapObjectSet()
        wrap = None
        for i in range(wset.getSize()):
            w = wset.get(i)
            if w.getName() == wn:
                wrap = osim.WrapEllipsoid.safeDownCast(w)
                break
        if wrap is None:
            continue
        br = np.asarray(base["dimensions"], dtype=float)
        bt = np.asarray(base["translation"], dtype=float)
        brot = np.asarray(base["xyz_body_rotation"], dtype=float)
        radii = br * params.radii_scale
        trans = bt + params.translation_delta.copy()
        if wn.endswith("_l"):
            # mirror z translation delta (and keep baseline z sign structure)
            trans = bt.copy()
            d = params.translation_delta.copy()
            d[2] = -d[2]
            trans = bt + d
            rot = brot + params.rotation_delta * np.array([1.0, -1.0, 1.0])
        else:
            rot = brot + params.rotation_delta
        wrap.set_dimensions(osim.Vec3(float(radii[0]), float(radii[1]), float(radii[2])))
        wrap.set_translation(osim.Vec3(float(trans[0]), float(trans[1]), float(trans[2])))
        wrap.set_xyz_body_rotation(osim.Vec3(float(rot[0]), float(rot[1]), float(rot[2])))
        if params.quadrant_mode != "keep":
            try:
                if params.quadrant_mode == "all":
                    wrap.set_quadrant("all")
                elif wn.endswith("_r"):
                    wrap.set_quadrant("z" if params.quadrant_mode == "z" else "-z")
                else:
                    # left: invert z choice for anatomical mirroring of "keep"
                    if params.quadrant_mode == "z":
                        wrap.set_quadrant("-z")
                    elif params.quadrant_mode == "-z":
                        wrap.set_quadrant("z")
                    else:
                        wrap.set_quadrant(params.quadrant_mode)
            except Exception:  # noqa: BLE001
                pass


def params_within_constraints(
    baseline: dict[str, dict[str, Any]],
    params: EllipsoidParamVec,
) -> bool:
    if np.any(params.radii_scale < 1.0 - RADII_FRAC) or np.any(
        params.radii_scale > 1.0 + RADII_FRAC
    ):
        return False
    # translation relative to mean radius
    br = np.asarray(baseline.get("Chest_r", {}).get("dimensions", [0.1, 0.1, 0.1]))
    scale = float(np.mean(br))
    if np.any(np.abs(params.translation_delta) > TRANS_FRAC * scale):
        return False
    if np.any(np.abs(params.rotation_delta) > ROT_ABS_RAD):
        return False
    return True


def _ik_in_degrees(meta: dict) -> bool:
    v = str(meta.get("inDegrees") or meta.get("in_degrees") or "").strip().lower()
    if v in ("yes", "true", "1"):
        return True
    if v in ("no", "false", "0"):
        return False
    return True


def sample_frame_indices(
    n: int,
    fail_mask: np.ndarray | None,
    *,
    max_fail: int = 40,
    max_ok: int = 40,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    rng = rng or np.random.default_rng(0)
    idx = np.arange(n)
    if fail_mask is None or fail_mask.size != n:
        return np.sort(rng.choice(idx, size=min(max_ok + max_fail, n), replace=False))
    fail_i = idx[fail_mask]
    ok_i = idx[~fail_mask]
    take_f = fail_i if len(fail_i) <= max_fail else rng.choice(fail_i, max_fail, replace=False)
    take_o = ok_i if len(ok_i) <= max_ok else rng.choice(ok_i, max_ok, replace=False)
    return np.sort(np.concatenate([take_f, take_o]))


def objective_on_samples(
    *,
    osim,
    baseline_model_path: str,
    candidate_model_path: str,
    ik_path: str,
    sample_idx: np.ndarray,
    ok_mask: np.ndarray,
    muscles: Sequence[str] | None = None,
) -> dict[str, float]:
    """Compute objective terms on sampled IK frames."""
    from optimization.ricto_io import read_opensim_storage

    m0 = osim.Model(baseline_model_path)
    s0 = m0.initSystem()
    m1 = osim.Model(candidate_model_path)
    s1 = m1.initSystem()
    names = list(muscles) if muscles else list_chest_path_muscles(m0)
    names = [n for n in names if m1.getMuscles().contains(n)]
    ik_df, meta = read_opensim_storage(ik_path)
    tcol = "time" if "time" in ik_df.columns else "Time"
    indeg = _ik_in_degrees(meta)
    times = ik_df[tcol].to_numpy(dtype=float)

    len0_all = {m: np.full(len(times), np.nan) for m in names}
    len1_all = {m: np.full(len(times), np.nan) for m in names}
    length_err = []
    ma_err = []

    for fi in sample_idx:
        row = ik_df.iloc[int(fi)]
        _apply_ik_row(osim, m0, s0, row, indeg)
        _apply_ik_row(osim, m1, s1, row, indeg)
        for m in names:
            mus0 = m0.getMuscles().get(m)
            mus1 = m1.getMuscles().get(m)
            try:
                l0 = float(mus0.getGeometryPath().getLength(s0))
                l1 = float(mus1.getGeometryPath().getLength(s1))
            except Exception:  # noqa: BLE001
                continue
            len0_all[m][fi] = l0
            len1_all[m][fi] = l1
            if ok_mask[fi]:
                length_err.append((l0 - l1) ** 2)
                a0 = numerical_moment_arms(osim, m0, s0, mus0)
                a1 = numerical_moment_arms(osim, m1, s1, mus1)
                for c in L5S1_COORDS:
                    if np.isfinite(a0.get(c, np.nan)) and np.isfinite(a1.get(c, np.nan)):
                        ma_err.append((a0[c] - a1[c]) ** 2)

    # jump count needs denser series — evaluate all frames for lengths only
    for fi, (_, row) in enumerate(ik_df.iterrows()):
        if fi in set(int(i) for i in sample_idx):
            continue
        # skip full scan here for speed; jumps estimated on sample densification
        # caller should run full detect after optimize
        pass

    n_jumps = 0
    smooth = 0.0
    for m in names:
        # fill missing by re-sim all frames for this muscle if needed — expensive.
        # Use sample series only for smoothness; jumps via full pass optional flag.
        series = len1_all[m]
        finite = np.isfinite(series)
        if finite.sum() >= 3:
            idx = np.where(finite)[0]
            vals = series[idx]
            if len(vals) >= 3:
                smooth = max(smooth, float(np.nanmean(np.abs(np.diff(vals, n=2)))))
            n_jumps += length_jump_count(vals, times[idx])

    return {
        "n_jumps": float(n_jumps),
        "length_mse": float(np.mean(length_err)) if length_err else 0.0,
        "ma_mse": float(np.mean(ma_err)) if ma_err else 0.0,
        "smooth": float(smooth),
    }


def full_jump_count(
    osim, model_path: str, ik_path: str, muscles: Sequence[str] | None = None,
) -> int:
    from wrap_detect_lib import detect_length_jumps
    islands, jumped = detect_length_jumps(
        osim, model_path, ik_path, muscles=muscles, dl_m=JUMP_DL_M,
    )
    return len(islands)


def write_candidate_osim(
    osim,
    baseline_model_path: str,
    out_path: str,
    params: EllipsoidParamVec,
) -> dict[str, Any]:
    model = osim.Model(baseline_model_path)
    model.initSystem()
    baseline = get_chest_ellipsoid_params(osim, model)
    apply_ellipsoid_params(osim, model, baseline, params)
    model.finalizeConnections()
    model.initSystem()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    model.printToXML(out_path)
    return {
        "baseline": baseline,
        "params": {
            "radii_scale": params.radii_scale.tolist(),
            "translation_delta": params.translation_delta.tolist(),
            "rotation_delta": params.rotation_delta.tolist(),
            "quadrant_mode": params.quadrant_mode,
        },
        "applied": get_chest_ellipsoid_params(osim, model),
    }


FRAME_STRIDE = 5  # frames used for the length & penetration terms (jumps use all frames)


def step_jump_count(lengths: np.ndarray, dl_m: float = OPT_JUMP_DL_M) -> int:
    """Count all adjacent-frame length discontinuities |dL| >= dl_m (single or paired)."""
    a = np.asarray(lengths, dtype=float)
    if len(a) < 2:
        return 0
    d = np.diff(a)
    return int(np.sum(np.isfinite(d) & (np.abs(d) >= dl_m)))


def _rot_xyz_body(rot: np.ndarray) -> np.ndarray:
    rx, ry, rz = float(rot[0]), float(rot[1]), float(rot[2])
    cx, sx = np.cos(rx), np.sin(rx)
    cy, sy = np.cos(ry), np.sin(ry)
    cz, sz = np.cos(rz), np.sin(rz)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=float)
    Ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=float)
    Rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=float)
    return Rx @ Ry @ Rz


def _wrap_geom_from_params(
    baseline: dict[str, dict[str, Any]],
    params: EllipsoidParamVec,
    wn: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    base = baseline[wn]
    br = np.asarray(base["dimensions"], dtype=float)
    bt = np.asarray(base["translation"], dtype=float)
    brot = np.asarray(base["xyz_body_rotation"], dtype=float)
    radii = br * params.radii_scale
    if wn.endswith("_l"):
        d = params.translation_delta.copy()
        d[2] = -d[2]
        trans = bt + d
        rot = brot + params.rotation_delta * np.array([1.0, -1.0, 1.0])
    else:
        trans = bt + params.translation_delta
        rot = brot + params.rotation_delta
    return radii, trans, rot


def _compute_penetration_penalty(
    pts_by_wrap: dict[str, np.ndarray],
    baseline0: dict[str, dict[str, Any]],
    params: EllipsoidParamVec,
    f_margin: float = PENETRATION_F_MARGIN,
) -> tuple[int, float, float]:
    """Return (n_inside_f_lt_1, sum_margin_violation, min_f) across cached path points."""
    pen_hard = 0
    pen_margin = 0.0
    min_f = float("inf")
    for wn, pts in pts_by_wrap.items():
        if wn not in baseline0 or pts.size == 0:
            continue
        radii, trans, rot = _wrap_geom_from_params(baseline0, params, wn)
        R_bw = _rot_xyz_body(rot)
        # pts shape: (N, 3) in wrap body frame -> transform into ellipsoid local frame
        local = (pts - trans[None, :]) @ R_bw
        f_vals = np.sum((local / radii[None, :]) ** 2, axis=1)
        if f_vals.size > 0:
            cur_min = float(np.min(f_vals))
            if cur_min < min_f:
                min_f = cur_min
            pen_hard += int(np.sum(f_vals < 1.0))
            viol = f_margin - f_vals
            mask = viol > 0.0
            if np.any(mask):
                pen_margin += float(np.sum(viol[mask]))
    return pen_hard, pen_margin, min_f


def _preload_chunk(
    osim,
    baseline_model_path: str,
    ik_paths: Sequence[str],
    frame_stride: int,
) -> tuple[dict[str, dict[str, Any]], list[str], list[dict[str, Any]]]:
    """Load baseline model once and cache IK, baseline lengths, and wrap-body path points."""
    from optimization.ricto_io import read_opensim_storage

    base_model = osim.Model(baseline_model_path)
    s0 = base_model.initSystem()
    baseline0 = get_chest_ellipsoid_params(osim, base_model)
    names = list_chest_path_muscles(base_model)
    base_muscles = [(m, base_model.getMuscles().get(m)) for m in names]
    ground = base_model.getGround()

    # Map each Chest wrap object to (wrap_body, [(muscle_name, path_point), ...])
    wrap_bodies: dict[str, Any] = {
        wn: base_model.getBodySet().get(baseline0[wn]["body"])
        for wn in CHEST_WRAP_NAMES
        if wn in baseline0
    }
    wrap_path_pts: dict[str, list[Any]] = {wn: [] for wn in wrap_bodies}
    for m, mus0 in base_muscles:
        gp = mus0.getGeometryPath()
        pws = gp.getWrapSet()
        m_wraps = {pws.get(i).getWrapObjectName() for i in range(pws.getSize())}
        pps = gp.getPathPointSet()
        for wn in m_wraps:
            if wn in wrap_path_pts:
                for pi in range(pps.getSize()):
                    wrap_path_pts[wn].append(pps.get(pi))

    cached: list[dict[str, Any]] = []
    for ik in ik_paths:
        ik_df, meta = read_opensim_storage(ik)
        tcol = "time" if "time" in ik_df.columns else "Time"
        indeg = _ik_in_degrees(meta)
        times = ik_df[tcol].to_numpy(dtype=float)
        stride_idx = np.arange(0, len(times), frame_stride, dtype=int)
        l0_stride: dict[str, np.ndarray] = {
            m: np.full(len(stride_idx), np.nan, dtype=float) for m in names
        }
        pts_acc: dict[str, list[list[float]]] = {wn: [] for wn in wrap_bodies}
        for si, fi in enumerate(stride_idx):
            _apply_ik_row(osim, base_model, s0, ik_df.iloc[int(fi)], indeg)
            for m, mus0 in base_muscles:
                try:
                    l0_stride[m][si] = float(mus0.getGeometryPath().getLength(s0))
                except Exception:  # noqa: BLE001
                    continue
            for wn, body in wrap_bodies.items():
                for pp in wrap_path_pts[wn]:
                    try:
                        pg = pp.getLocationInGround(s0)
                        pb = ground.findStationLocationInAnotherFrame(s0, pg, body)
                        pts_acc[wn].append([float(pb.get(0)), float(pb.get(1)), float(pb.get(2))])
                    except Exception:  # noqa: BLE001
                        continue

        pts_by_wrap = {
            wn: (np.asarray(arr, dtype=np.float32) if arr else np.zeros((0, 3), dtype=np.float32))
            for wn, arr in pts_acc.items()
        }
        cached.append({
            "ik_df": ik_df,
            "times": times,
            "indeg": indeg,
            "stride_idx": stride_idx,
            "l0_stride": l0_stride,
            "pts_by_wrap": pts_by_wrap,
        })
    return baseline0, names, cached


def _eval_chunk(
    osim,
    baseline_model_path: str,
    baseline0: dict[str, dict[str, Any]],
    names: Sequence[str],
    cached_jobs: Sequence[dict[str, Any]],
    params: EllipsoidParamVec,
) -> tuple[int, float, int, int, float, float]:
    """Evaluate one candidate on a cached chunk of IK trials."""
    m1 = osim.Model(baseline_model_path)
    m1.initSystem()
    apply_ellipsoid_params(osim, m1, baseline0, params)
    m1.finalizeConnections()
    s1 = m1.initSystem()
    cand_muscles = [
        (m, m1.getMuscles().get(m)) for m in names if m1.getMuscles().contains(m)
    ]

    jump_sum = 0
    length_sum = 0.0
    n_len = 0
    pen_hard_sum = 0
    pen_margin_sum = 0.0
    min_f = float("inf")
    for cj in cached_jobs:
        ik_df = cj["ik_df"]
        times = cj["times"]
        indeg = cj["indeg"]
        stride_idx = cj["stride_idx"]
        l0_stride = cj["l0_stride"]
        n_frames = len(times)
        len1_all = {m: np.full(n_frames, np.nan, dtype=float) for m, _ in cand_muscles}

        ph, pm, mf = _compute_penetration_penalty(
            cj["pts_by_wrap"], baseline0, params,
        )
        pen_hard_sum += ph
        pen_margin_sum += pm
        if mf < min_f:
            min_f = mf

        for fi in range(n_frames):
            _apply_ik_row(osim, m1, s1, ik_df.iloc[fi], indeg)
            for m, mus1 in cand_muscles:
                try:
                    len1_all[m][fi] = float(mus1.getGeometryPath().getLength(s1))
                except Exception:  # noqa: BLE001
                    continue

        for m, _ in cand_muscles:
            series = len1_all[m]
            jump_sum += step_jump_count(series, dl_m=OPT_JUMP_DL_M)
            l0_vals = l0_stride[m]
            l1_vals = series[stride_idx]
            valid = np.isfinite(l0_vals) & np.isfinite(l1_vals)
            if np.any(valid):
                diff = l0_vals[valid] - l1_vals[valid]
                length_sum += float(np.sum(diff * diff))
                n_len += int(np.sum(valid))

    return jump_sum, length_sum, n_len, pen_hard_sum, pen_margin_sum, min_f


def _chunk_worker_loop(
    baseline_model_path: str,
    ik_paths: list[str],
    frame_stride: int,
    in_q,
    out_q,
) -> None:
    """Persistent worker owning one fixed IK chunk (100% cache hit rate)."""
    import _fitting_paths  # noqa: F401  (spawn worker: sets sys.path)

    osim = import_opensim()
    baseline0, names, cached = _preload_chunk(
        osim, baseline_model_path, ik_paths, frame_stride,
    )
    out_q.put(("ready", None))
    while True:
        msg = in_q.get()
        if msg is None:
            break
        params = EllipsoidParamVec.from_list(msg)
        res = _eval_chunk(
            osim, baseline_model_path, baseline0, names, cached, params,
        )
        out_q.put(("res", res))


def optimize_ellipsoid(
    *,
    namecode: str,
    baseline_model_path: str,
    ik_jobs: list[dict],
    maxiter: int = 40,
    maxfev: int = 30,
    grid_radii: Sequence[float] = (0.95, 1.0, 1.05, 1.10, 1.15),
    grid_post_m: Sequence[float] = (0.0, 0.005, 0.010, 0.015),
    refine: bool = True,
    tag: str = "",
    workers: int = 16,
) -> dict[str, Any]:
    """Grid search + optional Nelder-Mead refine. Returns params + paths."""
    try:
        from scipy.optimize import minimize
    except ImportError:  # pragma: no cover
        minimize = None
        refine = False

    osim = import_opensim()
    out_dir = chest_out_dir(namecode, "A")
    history: list[dict] = []
    _base_model = osim.Model(baseline_model_path)
    _base_model.initSystem()
    _baseline0 = get_chest_ellipsoid_params(osim, _base_model)
    names = list_chest_path_muscles(_base_model)

    ik_paths = [job["ik_path"] for job in ik_jobs]
    n_workers = max(1, min(int(workers), len(ik_paths) or 1))
    print(
        f"[A] preload {len(ik_paths)} trials (workers={n_workers}, "
        f"len_stride={FRAME_STRIDE})…",
        flush=True,
    )

    procs: list[Any] = []
    in_qs: list[Any] = []
    out_q: Any = None
    cached_jobs: list[dict[str, Any]] = []

    if n_workers > 1:
        ctx = mp.get_context("spawn")
        out_q = ctx.Queue()
        chunks: list[list[str]] = [[] for _ in range(n_workers)]
        for i, pth in enumerate(ik_paths):
            chunks[i % n_workers].append(pth)
        for ch in chunks:
            iq = ctx.Queue()
            proc = ctx.Process(
                target=_chunk_worker_loop,
                args=(baseline_model_path, ch, FRAME_STRIDE, iq, out_q),
            )
            proc.start()
            procs.append(proc)
            in_qs.append(iq)
        for _ in procs:
            tag_msg, _ = out_q.get()
            if tag_msg != "ready":
                raise RuntimeError("Worker failed to initialize")
    else:
        _, names, cached_jobs = _preload_chunk(
            osim, baseline_model_path, ik_paths, FRAME_STRIDE,
        )

    def score_params(params: EllipsoidParamVec) -> float:
        if not params_within_constraints(_baseline0, params):
            return 1e6

        if n_workers > 1:
            plist = params.to_list()
            for iq in in_qs:
                iq.put(plist)
            jump_sum = 0
            length_sum = 0.0
            n_len = 0
            pen_hard_sum = 0
            pen_margin_sum = 0.0
            min_f = float("inf")
            for _ in procs:
                _, (js, ls, nl, ph, pm, mf) = out_q.get()
                jump_sum += js
                length_sum += ls
                n_len += nl
                pen_hard_sum += ph
                pen_margin_sum += pm
                if mf < min_f:
                    min_f = mf
        else:
            jump_sum, length_sum, n_len, pen_hard_sum, pen_margin_sum, min_f = _eval_chunk(
                osim, baseline_model_path, _baseline0, names, cached_jobs, params,
            )

        length_mse = length_sum / max(n_len, 1)
        param_pen = float(
            np.sum((params.radii_scale - 1.0) ** 2)
            + np.sum(params.translation_delta ** 2) / 0.01 ** 2
            + np.sum(params.rotation_delta ** 2) / ROT_ABS_RAD ** 2
        )
        cost = (
            W_JUMP * jump_sum
            + W_PEN_HARD * pen_hard_sum
            + W_PEN_MARGIN * pen_margin_sum
            + W_LENGTH * length_mse
            + W_PARAM * param_pen
        )
        history.append({
            "params": params.to_list(),
            "n_jumps": jump_sum,
            "pen_hard": pen_hard_sum,
            "pen_margin": pen_margin_sum,
            "min_f": min_f if np.isfinite(min_f) else None,
            "length_mse": length_mse,
            "cost": cost,
        })
        return cost

    try:
        # --- coarse grid on isotropic scale + posterior translation ---
        best = EllipsoidParamVec.identity()
        best_cost = float("inf")
        for sc in grid_radii:
            for post in grid_post_m:
                p = EllipsoidParamVec(
                    radii_scale=np.array([sc, sc, sc], dtype=float),
                    translation_delta=np.array([-post, 0.0, 0.0], dtype=float),  # -X posterior
                    rotation_delta=np.zeros(3),
                    quadrant_mode="keep",
                )
                c = score_params(p)
                print(f"[A-grid] scale={sc:.2f} post={post:.3f} cost={c:.4g}", flush=True)
                if c < best_cost:
                    best_cost = c
                    best = p

        if refine and minimize is not None:
            x0 = np.array(best.to_list()[:9], dtype=float)

            n_eval = [0]

            def fun(x):
                vec = EllipsoidParamVec(
                    radii_scale=np.asarray(x[0:3], dtype=float),
                    translation_delta=np.asarray(x[3:6], dtype=float),
                    rotation_delta=np.asarray(x[6:9], dtype=float),
                    quadrant_mode=best.quadrant_mode,
                )
                c = score_params(vec)
                n_eval[0] += 1
                h = history[-1] if history else {}
                print(
                    f"[A-NM] eval {n_eval[0]}/{maxfev} cost={c:.4g} "
                    f"jumps={h.get('n_jumps', '?')} pen={h.get('pen_hard', '?')} "
                    f"min_f={h.get('min_f', '?')} x={np.round(x, 4).tolist()}",
                    flush=True,
                )
                return c

            # Jump count is integer-valued, so the cost is piecewise flat; use a
            # coarse initial simplex (5% radii, 5 mm, 0.05 rad) instead of scipy's
            # 0.00025 default step for zero-valued entries.
            steps = np.array([0.05] * 3 + [0.005] * 3 + [0.05] * 3)
            simplex = np.vstack([x0] + [x0 + np.eye(9)[i] * steps[i] for i in range(9)])
            print(f"[A] Nelder-Mead refine (max {maxfev} evaluations)…", flush=True)
            res = minimize(fun, x0, method="Nelder-Mead",
                           options={"maxiter": maxiter, "maxfev": maxfev,
                                    "initial_simplex": simplex,
                                    "xatol": 1e-3, "fatol": 1e-3})
            best = EllipsoidParamVec(
                radii_scale=np.asarray(res.x[0:3], dtype=float),
                translation_delta=np.asarray(res.x[3:6], dtype=float),
                rotation_delta=np.asarray(res.x[6:9], dtype=float),
                quadrant_mode=best.quadrant_mode,
            )
            best_cost = float(res.fun)
        elif refine and minimize is None:
            print("[A] scipy not installed — skipping Nelder-Mead refine", flush=True)
    finally:
        for iq in in_qs:
            try:
                iq.put(None)
            except Exception:  # noqa: BLE001
                pass
        for proc in procs:
            proc.join(timeout=10)
            if proc.is_alive():
                proc.terminate()

    from PATH_RULE import ResultPaths
    rp = ResultPaths(namecode)
    sub = rp.sub_label
    out_osim = rp.chestfix_model_path(tag)
    os.makedirs(os.path.dirname(out_osim), exist_ok=True)
    info = write_candidate_osim(osim, baseline_model_path, out_osim, best)
    payload = {
        "namecode": namecode,
        "sub_label": sub,
        "out_osim": out_osim,
        "best_cost": best_cost,
        "best_params": info["params"],
        "applied_ellipsoid": info["applied"],
        "baseline_ellipsoid": info["baseline"],
        "history": history[-50:],
        "n_ik_jobs": len(ik_jobs),
        "objective_weights": {
            "W_JUMP": W_JUMP,
            "OPT_JUMP_DL_M": OPT_JUMP_DL_M,
            "PENETRATION_F_MARGIN": PENETRATION_F_MARGIN,
            "W_PEN_HARD": W_PEN_HARD,
            "W_PEN_MARGIN": W_PEN_MARGIN,
            "W_LENGTH": W_LENGTH,
            "W_PARAM": W_PARAM,
            "frame_stride": FRAME_STRIDE,
            "workers": n_workers,
        },
    }
    json_path = os.path.join(out_dir, f"chest_params_{sub}{tag}.json")
    write_json(json_path, payload)
    return payload


def fit_chest_wrap_for_subject(
    namecode: str,
    *,
    workers: int = 16,
    maxiter: int = 40,
    maxfev: int = 30,
    refine: bool = True,
    tag: str = "",
) -> dict[str, Any]:
    """Run ``chest_wrap_geometry_fitting`` on ALL valid IK trials of one subject.

    Collects every IK ``.mot`` across all conditions of ``namecode`` (excluding
    ``error_log`` segments), fits the Chest_l/Chest_r ellipsoid against
    ``SUB{n}_Scaled.osim``, and writes ``Model_osim/SUB{n}_ChestFix{tag}.osim``.
    """
    from PATH_RULE import ConditionPaths, ResultPaths

    rp = ResultPaths(namecode)
    baseline = rp.model_path("")
    if not os.path.isfile(baseline):
        raise FileNotFoundError(
            f"Baseline scaled osim missing for {namecode}: {baseline}"
        )

    ik_jobs: list[dict[str, Any]] = []
    missing_ik: list[tuple[str, str]] = []
    for cond in rp.conditions:
        cp = ConditionPaths(rp, cond)
        err_set = set(cp.error_log or [])
        for seg in cp.all_sections():
            if seg in err_set:
                continue
            ik_path = cp.ik_path(seg)
            if os.path.isfile(ik_path):
                ik_jobs.append({
                    "namecode": namecode,
                    "condition": cond,
                    "segment": seg,
                    "app": "MeasuredEHF",
                    "model_path": baseline,
                    "ik_path": ik_path,
                })
            else:
                missing_ik.append((cond, seg))

    if not ik_jobs:
        raise RuntimeError(
            f"No IK .mot files found for {namecode}; run IK before "
            f"chest_wrap_geometry_fitting."
        )
    if missing_ik:
        print(
            f"[chest_wrap_geometry_fitting] WARNING {namecode}: "
            f"{len(missing_ik)} non-error_log IK file(s) missing "
            f"(using {len(ik_jobs)} available trials; sample missing: "
            f"{missing_ik[:5]})",
            flush=True,
        )

    print(
        f"[chest_wrap_geometry_fitting] {namecode} ({rp.sub_label}): "
        f"baseline={os.path.basename(baseline)}  n_ik_jobs={len(ik_jobs)}  "
        f"workers={workers}",
        flush=True,
    )
    return optimize_ellipsoid(
        namecode=namecode,
        baseline_model_path=baseline,
        ik_jobs=ik_jobs,
        maxiter=maxiter,
        maxfev=maxfev,
        refine=refine,
        tag=tag,
        workers=workers,
    )
