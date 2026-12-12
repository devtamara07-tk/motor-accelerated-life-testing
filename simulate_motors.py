"""Simulate an accelerated life test (ALT) of submersible motors.

Everything here is SIMULATED with ASSUMED parameters. It demonstrates the method
(heat stress, Arrhenius aging, Weibull failure times, a hidden failure mode).
It does not describe any real motor, pump or test.

Idea
----
- 18 motors in 3 tanks. Each tank is held at a different water temperature
  (the stress): 35, 50 and 65 C. Hotter water -> hotter windings -> faster aging.
- Winding aging follows the Arrhenius law: life shortens exponentially with 1/T.
- Failure uses cumulative damage: a motor fails when the damage it has collected
  (sum of dt / life at the temperature of that hour) reaches its own random
  "life budget", drawn from a Weibull distribution.
- Before an insulation failure the motor draws a bit more current and runs
  hotter (a degradation signature the sensors can see).
- A second failure mode, the mechanical seal (rubber cracks, water enters),
  has NO sensor signature. It ages with water temperature too (lower activation
  energy). When it happens, the motor is simply dead.

Run:  python simulate_motors.py   (writes the files in ./data)
"""
import os

import numpy as np
import pandas as pd

K_B = 8.617e-5  # Boltzmann constant, eV/K

CFG = dict(
    seed=7,
    hours=4000,                # length of the test
    step=6,                    # record one row every 6 hours
    water_setpoints={"A": 35.0, "B": 50.0, "C": 65.0},   # stress levels, deg C
    motors_per_group=6,
    class_limit_c=155.0,       # assumed insulation Class F maximum winding temperature
    rated_current_a=10.0,      # assumed
    rise_at_rated_k=80.0,      # assumed winding rise over water at rated load
    # winding insulation aging (assumed values)
    ref_winding_c=115.0,
    eta_ref_h=12000.0,         # characteristic life at the reference winding temperature
    ea_motor_ev=1.0,           # activation energy
    beta_motor=3.0,            # Weibull shape (wear-out)
    # mechanical seal aging (assumed values) - depends on water temperature
    ref_water_c=50.0,
    eta_seal_ref_h=9000.0,
    ea_seal_ev=0.6,
    beta_seal=1.3,
)


def eta(temp_c, ref_c, eta_ref, ea):
    """Characteristic life (hours) at a temperature, Arrhenius law."""
    return eta_ref * np.exp(ea / K_B * (1.0 / (temp_c + 273.15) - 1.0 / (ref_c + 273.15)))


def simulate(cfg=CFG):
    rng = np.random.default_rng(cfg["seed"])
    rows, motors = [], []
    n = 0
    for g, water_set in cfg["water_setpoints"].items():
        for _ in range(cfg["motors_per_group"]):
            n += 1
            mid = f"M{n:02d}"
            load0 = rng.normal(1.0, 0.03)                 # unit-to-unit variation
            w_motor = rng.weibull(cfg["beta_motor"])      # life budget (insulation)
            w_seal = rng.weibull(cfg["beta_seal"])        # life budget (seal)
            d_motor = d_seal = 0.0
            wander = 0.0
            offset_b = rng.normal(-1.0, 0.5)              # sensor B reads slightly different
            temps, fail_h, cause = [], None, "none"
            for h in range(cfg["hours"]):
                wander = 0.98 * wander + rng.normal(0, 0.25)
                water = water_set + wander + 1.0 * np.sin(2 * np.pi * h / 24)
                load = load0 * (1 + 0.015 * np.sin(2 * np.pi * h / 168))
                s = min(d_motor / w_motor, 1.0)           # degradation progress 0..1
                rise = cfg["rise_at_rated_k"] * load ** 2 * (1 + 0.25 * s ** 3)
                t_wind = water + rise
                temps.append(t_wind)
                d_motor += 1.0 / eta(t_wind, cfg["ref_winding_c"], cfg["eta_ref_h"], cfg["ea_motor_ev"])
                d_seal += 1.0 / eta(water, cfg["ref_water_c"], cfg["eta_seal_ref_h"], cfg["ea_seal_ev"])
                if d_motor >= w_motor or d_seal >= w_seal:
                    fail_h = h
                    cause = "insulation" if d_motor >= w_motor else "seal"
                    break
                if h % cfg["step"] == 0:
                    current = cfg["rated_current_a"] * load * (1 + 0.12 * s ** 3) * (1 + rng.normal(0, 0.01))
                    rows.append(dict(
                        time_h=h, motor_id=mid, group=g,
                        water_temp_c=round(water + rng.normal(0, 0.3), 2),
                        stator_temp_a_c=round(t_wind + rng.normal(0, 0.5), 2),
                        stator_temp_b_c=round(t_wind + offset_b + rng.normal(0, 0.5), 2),
                        current_a=round(current, 3),
                    ))
            motors.append(dict(
                motor_id=mid, group=g, water_setpoint_c=water_set,
                failed=int(fail_h is not None),
                time_h=fail_h if fail_h is not None else cfg["hours"],
                cause_hidden=cause,                      # known only after teardown
                mean_winding_temp_c=round(float(np.mean(temps)), 2),
            ))
    return pd.DataFrame(rows), pd.DataFrame(motors)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    os.makedirs(out, exist_ok=True)
    readings, motors = simulate()
    readings.to_csv(os.path.join(out, "motor_readings.csv"), index=False)
    motors.to_csv(os.path.join(out, "motor_outcomes.csv"), index=False)
    print(readings.shape, "readings;", len(motors), "motors")
    print(motors.groupby("group")[["failed"]].sum().T)
    print(motors.groupby(["group", "cause_hidden"]).size())
