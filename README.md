# Motor accelerated life testing (simulated)

A small, honest sandbox for **accelerated life testing (ALT)** of electric motors:
run motors hotter than normal so they fail sooner, then use a life model to estimate how long they would last at normal temperature.

**Live dashboard:** https://devtamara07-tk.github.io/motor-accelerated-life-testing/dashboard.html

**Log your own readings:** https://devtamara07-tk.github.io/motor-accelerated-life-testing/log.html

> **All data here is simulated and all parameters are assumptions.** This repo shows a *method*. It says nothing about the real life of any real motor.

## Why this exists

I come from industrial maintenance, not software. My first AI project was a pump-test dashboard that I built with Copilot without really understanding the code. It never worked well, and the test data was not mine to share. This repo restarts the idea the right way: simulated data, open code, and a clear question.

The question comes from real experience. In long tests of submersible motors, the motors themselves usually survived, even in warm tanks. What failed was a **mechanical seal**: the rubber cracked and water got in. No temperature or current sensor can see a seal, so the test could not give a clean answer. The simulator reproduces that trap on purpose.

## What is in the box

| File | What it does |
|---|---|
| `simulate_motors.py` | Simulates 18 motors in three tanks (35, 50 and 65 °C water) for 4,000 h. Writes `data/motor_readings.csv` (every 6 h: water temp, two stator sensors, current) and `data/motor_outcomes.csv` (who failed, when, and the hidden cause). |
| `analyze_alt.py` | Fits a Weibull-Arrhenius life model by maximum likelihood, with censoring. Fits twice (counting every failure vs. treating seal failures as censored), predicts life at normal use, and tests the early-warning rules. Writes `data/alt_results.json`. |
| `log.html` | Phone-friendly entry page (Stage 2). Type in readings (water, stator A/B, current) and the curves, headroom and warnings update immediately. Readings are stored only in the phone's browser; export and import as CSV. Has a button that loads a simulated demo motor. |
| `dashboard.html` | Static dashboard. Time slider, per-motor curves, thermal headroom, drift warnings, fleet status table, and the ALT result. No libraries, no server code. |

## The ideas

- **Arrhenius law:** life shortens exponentially with temperature, `life(T) = life_ref · exp(Ea/k · (1/T − 1/T_ref))`. The old "10 °C rule" (life halves per 10 °C) is a rough version of it.
- **Weibull distribution:** describes how failure times scatter. The shape β says whether failures are early, random or wear-out.
- **Censoring:** motors still running at the end of the test are not "survivors forever". They carry information and must be counted properly.
- **Competing failure modes:** a failure with a hidden cause (the seal) pollutes a fit made for another cause (the insulation).
- **Thermal headroom:** insulation class limit minus the hottest measured winding temperature. Class F is assumed here at 155 °C. Check IEC 60034-1 / NEMA MG 1 and the motor nameplate for real work.
- **Drift warning:** the rise of the stator above the water, compared with the motor's own first 7 days. Insulation damage shows up as a slow drift. A seal does not.

## What the simulation shows

With the default seed, 12 of 18 motors fail. 3 of those 12 are seal failures with no warning. The life estimate at 110 °C winding comes out about 20 % low if every failure is counted as a motor failure, and about 9 % low when seal failures are treated as censored (truth in the simulator: 17,727 h). Eighteen motors is a small sample, so expect that scatter.

## Run it

```bash
pip install -r requirements.txt
python simulate_motors.py
python analyze_alt.py
python -m http.server        # then open http://localhost:8000/dashboard.html
```

(Opening `dashboard.html` by double-click blocks loading the data files in most browsers, so use the small server above.)

## Roadmap

1. **Simulator and dashboard** (done).
2. **A phone entry form** for readings that updates the curves and warnings (first version: `log.html`, data stays on the device). Next: optional sync to a Google Sheet.
3. A photo of a panel or display, read by a vision model.
4. A camera or sensors for live data. A planted aquarium could be a first real test bench.

## Limits

Simulated physics, assumed constants, small fleet, one temperature stress, no voltage, vibration or start-stop stress. Do not use it for real decisions.
