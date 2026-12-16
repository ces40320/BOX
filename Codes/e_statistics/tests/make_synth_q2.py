"""Synthetic §3.1 Q2 long table for testing R/lmm_q2.R (LMM_Q2_PLAN W1-C).

Known fixed effects (N/kg): tempo 16-10 = +0.05, heavy-light = +0.30, section BC-AB = +0.10, CA-AB = 0,
hand R-L = +0.02; intercept 1.0. --singular sets sub:section and sub:hand variance to 0.
Usage: python make_synth_q2.py OUT.csv [--singular] [--seed N]
"""
import argparse

import numpy as np
import pandas as pd


def make(singular: bool, seed: int, n_sub=7, n_cyc=15) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    sd = dict(sub=0.15, cond=0.08, section=0.0 if singular else 0.06,
              hand=0.0 if singular else 0.05, cyc=0.05, res=0.10)
    conds = [(7, "light", t) for t in (10, 16)] + [(None, "heavy", t) for t in (10, 16)]
    sec_eff = {"AB": 0.0, "BC": 0.10, "CA": 0.0}
    height = rng.normal(1720, 60, n_sub); bm = rng.normal(70, 8, n_sub)
    hz = (height - height.mean()) / height.std(ddof=1); bz = (bm - bm.mean()) / bm.std(ddof=1)
    rows = []
    for i in range(n_sub):
        s = f"SUB{i + 1}"; heavy = 10 if i % 2 else 15
        u_sub = rng.normal(0, sd["sub"])
        u_sec = {k: rng.normal(0, sd["section"]) for k in sec_eff}
        u_hand = {h: rng.normal(0, sd["hand"]) for h in "LR"}
        for mass, load, tempo in conds:
            mass = mass or heavy; cond = f"{mass}kg_{tempo}bpm"; u_cond = rng.normal(0, sd["cond"])
            for c in range(1, n_cyc + 1):
                for sec in sec_eff:
                    seg = f"{c}{sec}"; cs = f"{s}_{cond}_{seg}"; u_cyc = rng.normal(0, sd["cyc"])
                    for hand in "LR":
                        y = (1.0 + 0.05 * (tempo == 16) + 0.30 * (load == "heavy") + sec_eff[sec]
                             + 0.02 * (hand == "R") + 0.03 * hz[i] + u_sub + u_cond + u_sec[sec]
                             + u_hand[hand] + u_cyc + rng.normal(0, sd["res"]))
                        rows.append(dict(sub=s, cond=cond, seg=seg, cond_seg=cs, section=sec, hand=hand,
                                         tempo_bpm=tempo, box_mass_kg=float(mass), load_level=load,
                                         heavy_mass_kg=float(heavy), body_mass_kg=bm[i], height_mm=height[i],
                                         bodymass_z=bz[i], height_z=hz[i],
                                         RMSE_Resultant_vector_Nkg=y,
                                         bias_Vertical_Nkg=rng.normal(0.05 if hand == "L" else -0.05, 0.1)))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--singular", action="store_true"); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    df = make(a.singular, a.seed); df.to_csv(a.out, index=False); print(a.out, df.shape)
