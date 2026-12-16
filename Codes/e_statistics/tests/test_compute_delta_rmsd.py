# -*- coding: utf-8 -*-
"""Tests for compute_delta_rmsd (LMM_Q2_PLAN W1-B)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compute_delta_rmsd as cd  # noqa: E402

T = 101
CURVE = 20 * np.sin(np.linspace(0, np.pi, T))


@pytest.mark.parametrize("n", [6, 10])
def test_loo_rmsd_recovers_sigma(n):
    # E[RMSD²] = σ²(1 + 1/(n−1)) exactly for i.i.d. noise. 2000 cells × n × 101 points:
    # relative SE of mean RMSD² ≈ sqrt(2/(2000·n·101))·~1.1 < 0.25%, so 2% tol is >8 SE (seed fixed).
    rng = np.random.default_rng(12345)
    sigma = 0.7
    vals = [cd.loo_rmsd(CURVE + rng.normal(0, sigma, (n, T))) ** 2 for _ in range(2000)]
    got = np.mean(np.concatenate(vals))
    exp = sigma ** 2 * (1 + 1 / (n - 1))
    assert got == pytest.approx(exp, rel=0.02)
    # sigma_hat_pointwise is unbiased for σ² (squared)
    sh = np.mean([cd.sigma_hat_pointwise(CURVE + rng.normal(0, sigma, (n, T))) ** 2 for _ in range(500)])
    assert sh == pytest.approx(sigma ** 2, rel=0.03)


def _write(root, axis, name, df):
    d = root / "MeasuredEHF" / axis
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / name, index=False)


def _series(conds_n, sec="AB", seed=0, mass_scale=True):
    rng = np.random.default_rng(seed)
    recs = []
    for cond, n in conds_n:
        for i in range(n):
            recs.append([cond, f"{i+1}{sec}"] + list(CURVE + rng.normal(0, 1, T)))
    return pd.DataFrame(recs, columns=["cond", "seg"] + [f"p{t:03d}" for t in range(T)])


def _make_root(tmp_path, conds_n=(("7kg_10bpm", 6), ("15kg_10bpm", 3))):
    for k, axis in enumerate(cd.AXES3):
        _write(tmp_path, axis, "SUB1_L_AB.csv", _series(conds_n, seed=k))
    return tmp_path


def test_skip_and_rows_and_legacy_ignored(tmp_path):
    root = _make_root(tmp_path)
    # legacy section-less file (D14) with garbage content must be ignored
    (root / "MeasuredEHF" / "AP" / "SUB1_L.csv").write_text("junk\n1,2\n")
    rows, summ, skipped = cd.compute(root, roster=None)
    assert len(rows) == 6 and len(summ) == 1
    assert skipped.to_dict("records") == [dict(sub="SUB1", cond="15kg_10bpm", section="AB", hand="L", n_cycles=3)]
    assert set(rows["n_cycles"]) == {6}
    r = rows.iloc[0]
    assert r["RMSD_Resultant_vector_Nkg"] == pytest.approx(
        np.sqrt(r["RMSD_ML_Nkg"] ** 2 + r["RMSD_Vertical_Nkg"] ** 2 + r["RMSD_AP_Nkg"] ** 2))
    assert not any(c.startswith("RMSE") for c in rows.columns)
    ov = cd.overall(rows)
    assert len(ov) == 5


def test_mass_normalisation(tmp_path):
    root = _make_root(tmp_path, conds_n=(("10kg_10bpm", 5),))
    rows, _, _ = cd.compute(root, roster=None)
    F = pd.read_csv(root / "MeasuredEHF" / "ML" / "SUB1_L_AB.csv").iloc[:, 2:].to_numpy(float)
    assert rows["RMSD_ML_Nkg"].to_numpy() == pytest.approx(cd.loo_rmsd(F / 10.0))


def test_key_mismatch_raises(tmp_path):
    root = _make_root(tmp_path, conds_n=(("7kg_10bpm", 5),))
    p = root / "MeasuredEHF" / "AP" / "SUB1_L_AB.csv"
    df = pd.read_csv(p)
    df.loc[4, "seg"] = "9AB"
    df.to_csv(p, index=False)
    with pytest.raises(ValueError, match="keys differ"):
        cd.compute(root, roster=None)
