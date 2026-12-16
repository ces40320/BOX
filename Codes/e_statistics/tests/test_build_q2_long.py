# -*- coding: utf-8 -*-
"""Tests for build_q2_long (LMM_Q2_PLAN W1-A). Run from BOX:
python -m pytest Codes/e_statistics/tests -q -p no:cacheprovider"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_q2_long as b  # noqa: E402
import stats_inputs as si  # noqa: E402

SUB = "SUB1"


def _real_data():
    try:
        return si.ehf_root().is_dir()
    except Exception:
        return False


needs_data = pytest.mark.skipif(not _real_data(), reason="Analysis/Asymmetric/EHF not available")


def test_bad_mass_raises():
    m = pd.DataFrame({"sub": SUB, "cond": "heavy_10bpm", "section": "AB", "seg": "1AB", "hand": "L",
                      "axis": ["ML", "Vertical", "AP", "Resultant"], "app": "postRiCTO", "RMSE_full": 1.0})
    with pytest.raises(ValueError, match="does not match"):
        b.wide_rmse(m)


def test_missing_axis_raises():
    m = pd.DataFrame({"sub": SUB, "cond": "7kg_10bpm", "section": "AB", "seg": "1AB", "hand": "L",
                      "axis": ["ML", "Vertical", "Resultant"], "app": "postRiCTO", "RMSE_full": 1.0})
    with pytest.raises(ValueError, match="RMSE"):
        b.wide_rmse(m)


@needs_data
@pytest.mark.parametrize("roster", ["n7", "n8"])
def test_row_count(roster):
    metrics = b.load_metrics(roster)
    q2 = b.build_q2(metrics, b.vertical_bias(roster), roster)
    n_vert = int(((metrics.app == "postRiCTO") & (metrics.axis == "Vertical")).sum())
    print(f"{roster}: q2={len(q2)} vertical_metric_rows={n_vert}")
    assert len(q2) == n_vert
    si.assert_unique_keys(q2)
    assert list(q2.columns) == b.Q2_COLS
    assert q2[b.Q2_COLS[6:]].notna().all().all()


@needs_data
def test_vector_norm_matches_time_series():
    metrics = si.read_rmse_metrics(SUB)
    q2 = b.wide_rmse(metrics)
    q2 = q2[q2.app == "postRiCTO"].set_index(b.ROW_KEYS)
    pcols = [f"p{i:03d}" for i in range(101)]
    n = 0
    for f in si.series_files("postRiCTO", "Vertical", roster="n8"):
        if f.sub != SUB:
            continue
        sq = None
        for ax in b.AXIS3:
            p = si.read_series(f.path.parents[1] / ax / f.path.name).set_index(["cond", "seg"])
            r = si.read_series(si.ehf_root() / "MeasuredEHF" / ax / f.path.name).set_index(["cond", "seg"])
            assert set(p.index) == set(r.index)
            e2 = (p[pcols] - r.loc[p.index, pcols]) ** 2
            sq = e2 if sq is None else sq + e2.loc[sq.index]
        rm = np.sqrt(sq.mean(axis=1))
        for (cond, seg), v in rm.items():
            got = q2.loc[(SUB, cond, f.section, seg, f.hand), "RMSE_Resultant_vector_Nkg"]
            assert abs(v / si.parse_box_mass_kg(cond) - got) < 1e-9
            n += 1
    assert n > 0
