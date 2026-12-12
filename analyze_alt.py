"""Analyse the simulated accelerated life test.

1. Fit a Weibull-Arrhenius life model by maximum likelihood (with censoring):
     life(T) = eta_ref * exp(Ea/k * (1/T - 1/T_ref)),  failure times ~ Weibull(beta, life(T))
2. Do it twice, to show the effect of a hidden failure mode:
     naive  : every failure is counted as a motor-insulation failure
     proper : seal failures (known only after teardown) are treated as censored
3. Predict the motor life at a "normal use" winding temperature and compare with the
   simulator's true value.
4. Test the dashboard's early-warning rules: how many hours before failure does the
   first alert appear?

Run:  python analyze_alt.py   (reads ./data, writes data/alt_results.json)
"""
import json
import os

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from simulate_motors import CFG, K_B, eta

HERE = os.path.dirname(os.path.abspath(__file__))
T_REF_C = 115.0
NORMAL_USE_WINDING_C = 110.0       # "normal use": 30 C water + 80 K rise at rated load

# early-warning rules (the dashboard uses the same numbers)
HEADROOM_AMBER_K, HEADROOM_RED_K = 15.0, 8.0
DRIFT_AMBER, DRIFT_RED = 0.06, 0.12


def fit_weibull_arrhenius(temp_c, hours, failed):
    temp_k = np.asarray(temp_c) + 273.15
    t = np.asarray(hours, float)
    d = np.asarray(failed, bool)

    def nll(p):
        log_eta_ref, ea, log_beta = p
        beta = np.exp(log_beta)
        life = np.exp(log_eta_ref) * np.exp(ea / K_B * (1 / temp_k - 1 / (T_REF_C + 273.15)))
        z = (t / life) ** beta
        ll = np.where(d, np.log(beta / life) + (beta - 1) * np.log(t / life) - z, -z)
        return -ll.sum()

    best = None
    for ea0 in (0.5, 1.0, 1.5):
        r = minimize(nll, [np.log(8000), ea0, np.log(2.0)], method="Nelder-Mead",
                     options=dict(maxiter=4000, xatol=1e-6, fatol=1e-9))
        if best is None or r.fun < best.fun:
            best = r
    log_eta_ref, ea, log_beta = best.x
    life_normal = np.exp(log_eta_ref) * np.exp(ea / K_B * (1 / (NORMAL_USE_WINDING_C + 273.15) - 1 / (T_REF_C + 273.15)))
    return dict(ea_ev=float(ea), beta=float(np.exp(log_beta)),
                eta_ref_h=float(np.exp(log_eta_ref)), life_at_normal_use_h=float(life_normal))


def warning_lead_times(readings, outcomes):
    out = []
    for _, m in outcomes[outcomes.failed == 1].iterrows():
        r = readings[readings.motor_id == m.motor_id].sort_values("time_h").reset_index(drop=True)
        r["hot"] = r[["stator_temp_a_c", "stator_temp_b_c"]].max(axis=1)
        r["rise"] = r["hot"] - r["water_temp_c"]
        base = r["rise"].iloc[:28].median()
        r["drift"] = r["rise"].rolling(4).mean() / base - 1
        first_amber = r.loc[r.drift > DRIFT_AMBER, "time_h"].min()
        first_red = r.loc[r.drift > DRIFT_RED, "time_h"].min()
        out.append(dict(
            motor_id=m.motor_id, cause=m.cause_hidden, failed_at_h=int(m.time_h),
            first_amber_h=None if pd.isna(first_amber) else int(first_amber),
            first_red_h=None if pd.isna(first_red) else int(first_red)))
    return out


def main():
    readings = pd.read_csv(os.path.join(HERE, "data", "motor_readings.csv"))
    outcomes = pd.read_csv(os.path.join(HERE, "data", "motor_outcomes.csv"))

    naive = fit_weibull_arrhenius(outcomes.mean_winding_temp_c, outcomes.time_h, outcomes.failed)
    failed_proper = ((outcomes.failed == 1) & (outcomes.cause_hidden == "insulation")).astype(int)
    proper = fit_weibull_arrhenius(outcomes.mean_winding_temp_c, outcomes.time_h, failed_proper)
    true_life = float(eta(NORMAL_USE_WINDING_C, CFG["ref_winding_c"], CFG["eta_ref_h"], CFG["ea_motor_ev"]))

    groups = []
    for g, d in outcomes.groupby("group"):
        groups.append(dict(group=g, water_c=float(d.water_setpoint_c.iloc[0]), motors=int(len(d)),
                           failed=int(d.failed.sum()),
                           insulation=int(((d.cause_hidden == "insulation")).sum()),
                           seal=int(((d.cause_hidden == "seal")).sum()),
                           mean_winding_c=round(float(d.mean_winding_temp_c.mean()), 1)))

    leads = warning_lead_times(readings, outcomes)
    res = dict(
        note="Simulated data with assumed parameters. Shows the method, not real motor life.",
        test_hours=CFG["hours"], class_limit_c=CFG["class_limit_c"],
        normal_use_winding_c=NORMAL_USE_WINDING_C,
        true=dict(ea_ev=CFG["ea_motor_ev"], beta=CFG["beta_motor"], life_at_normal_use_h=true_life),
        fit_naive=naive, fit_seal_censored=proper, groups=groups, warning_lead_times=leads,
        rules=dict(headroom_amber_k=HEADROOM_AMBER_K, headroom_red_k=HEADROOM_RED_K,
                   drift_amber=DRIFT_AMBER, drift_red=DRIFT_RED),
    )
    with open(os.path.join(HERE, "data", "alt_results.json"), "w") as f:
        json.dump(res, f, indent=1)

    print("TRUE   Ea=%.2f beta=%.1f life@%dC=%.0f h" % (CFG["ea_motor_ev"], CFG["beta_motor"], NORMAL_USE_WINDING_C, true_life))
    for name, fit in (("naive", naive), ("proper", proper)):
        print("%-7s Ea=%.2f beta=%.2f life@%dC=%.0f h" % (name, fit["ea_ev"], fit["beta"], NORMAL_USE_WINDING_C, fit["life_at_normal_use_h"]))
    for l in leads:
        print(l)


if __name__ == "__main__":
    main()
