# -*- coding: utf-8 -*-
"""Synthetic test for check_hand_share (LMM_Q2_PLAN W1-D)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_hand_share as chs  # noqa: E402

P = [f"p{i:03d}" for i in range(101)]


def _series(rows):
    """rows: list of (cond, seg, window_value, outside_value)."""
    recs = []
    for cond, seg, win, out in rows:
        v = np.full(101, float(out))
        v[25:76] = win  # p025..p075 inclusive
        recs.append([cond, seg, *v])
    return pd.DataFrame(recs, columns=["cond", "seg", *P])


def _write(root, app, sub, hand, sec, df):
    d = root / app / "Vertical"
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / f"{sub}_{hand}_{sec}.csv", index=False)


def test_known_share_and_window(tmp_path):
    for app in chs.APPS_SHARE:
        # outside-window values (999) must not affect the result
        _write(tmp_path, app, "SUB1", "L", "AB", _series([("7kg_10bpm", "1AB", 60, 999), ("15kg_16bpm", "2AB", 30, 999)]))
        _write(tmp_path, app, "SUB1", "R", "AB", _series([("15kg_16bpm", "2AB", 70, 0), ("7kg_10bpm", "1AB", 40, 0)]))
        _write(tmp_path, app, "SUB1_L.csv".split("_")[0] + "x", "L", "AB", _series([]))  # non-matching name, ignored
    rows = chs.build_rows("n8", tmp_path)
    assert len(rows) == 4
    r = rows.set_index(["app", "seg"])["share_L"]
    assert r[("MeasuredEHF", "1AB")] == pytest.approx(0.6)
    assert r[("postRiCTO", "2AB")] == pytest.approx(0.3)
    s = chs.summarize(rows)
    assert set(s["n_trials"]) == {2} and set(s["n_subj"]) == {1}


def test_key_mismatch_raises():
    l = _series([("7kg_10bpm", "1AB", 1, 1)])
    r = _series([("7kg_10bpm", "2AB", 1, 1)])
    with pytest.raises(ValueError, match="key mismatch"):
        chs.pair_share("SUB1", "AB", "MeasuredEHF", l, r)
