"""
generate_synthetic_data.py
---------------------------
Generates a physically-motivated synthetic Vf(T) dataset in the exact CSV
format the Arduino sketch produces, so the analysis pipeline
(analyze_bandgap.py) can be built and tested before the physical circuit
exists (e.g. while it's still being built in Tinkercad).

Physics model
-------------
For a p-n junction held at a fixed forward current I_f, the diode equation
gives:

    V_f(T) = (n k T / q) * ln( I_f / I_s(T) + 1 )

The saturation current I_s(T) is strongly temperature dependent and is
commonly modelled as:

    I_s(T) = C * T^m * exp( -E_g / (k T) )

with m ~ 3 for silicon. Substituting and expanding shows that V_f(T) is
*approximately* linear in T over a modest range (a few tens of degrees to
~100 degrees C), and that the linear trend extrapolates back to
V_f(0) ~ E_g / q. That's the basis of the classic "bandgap voltage
reference" measurement this project reproduces.

This script solves the diode equation numerically at each temperature
(rather than using the linear approximation), so the resulting dataset has
the same slight curvature real data would, and adds Gaussian noise
representative of the Arduino's ADC resolution and DS18B20 accuracy.
"""

import csv
from pathlib import Path

import numpy as np

# ---------------------- Physical constants ----------------------
k_B = 1.380649e-23   # Boltzmann constant, J/K
q = 1.602176634e-19  # Elementary charge, C
EG_SI_EV = 1.12      # Accepted silicon bandgap at low T, eV (used as the "true" value)

# ---------------------- Model parameters ----------------------
IDEALITY_N = 1.0     # Diode ideality factor
I_FORWARD = 1.0e-3   # Fixed forward current set by the external current mirror, A
TEMP_EXPONENT_M = 3.0  # Is(T) ~ T^m exp(-Eg/kT); m~3 is typical for Si

# Choose C so that Vf(300 K) matches a realistic small-signal Si diode
# forward voltage at 1 mA (~0.60 V, e.g. a 1N4148-type junction).
VF_AT_300K = 0.60


def saturation_current_prefactor(vf_ref, t_ref):
    """Back out C in Is(T) = C * T^m * exp(-Eg/kT) from one reference point."""
    eg_j = EG_SI_EV * q
    is_ref = I_FORWARD / (np.exp(vf_ref * q / (IDEALITY_N * k_B * t_ref)) - 1.0)
    c = is_ref / (t_ref ** TEMP_EXPONENT_M * np.exp(-eg_j / (k_B * t_ref)))
    return c


def forward_voltage(temp_k, c):
    eg_j = EG_SI_EV * q
    is_t = c * temp_k ** TEMP_EXPONENT_M * np.exp(-eg_j / (k_B * temp_k))
    return (IDEALITY_N * k_B * temp_k / q) * np.log(I_FORWARD / is_t + 1.0)


def main(
    t_start_c=25.0,
    t_stop_c=80.0,
    t_step_c=5.0,
    vf_noise_std=0.0006,   # ~1 ADC count on a 10-bit ADC over a 5V range, oversampled
    temp_noise_std=0.05,   # DS18B20 typical accuracy, deg C
    seed=42,
    out_path=None,
):
    rng = np.random.default_rng(seed)

    t_ref_k = 300.15
    c = saturation_current_prefactor(VF_AT_300K, t_ref_k)

    setpoints_c = np.arange(t_start_c, t_stop_c + 1e-9, t_step_c)

    rows = []
    t_ms = 0
    for sp_c in setpoints_c:
        true_temp_c = sp_c + rng.normal(0, temp_noise_std * 0.3)  # small settle offset
        true_temp_k = true_temp_c + 273.15

        vf_true = forward_voltage(true_temp_k, c)
        vf_measured = vf_true + rng.normal(0, vf_noise_std)
        temp_measured = true_temp_c + rng.normal(0, temp_noise_std)

        t_ms += 15500  # ~ settle time + sample interval, matches the sketch's cadence
        rows.append([t_ms, f"{sp_c:.2f}", f"{temp_measured:.3f}", f"{vf_measured:.4f}", 0])

    out_path = out_path or (Path(__file__).resolve().parent.parent / "data" / "synthetic_bandgap_run.csv")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with out_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_ms", "setpoint_C", "temperature_C", "forward_voltage_V", "heater_on"])
        writer.writerows(rows)

    print(f"Wrote {len(rows)} synthetic samples to {out_path}")
    print(f"(Generated assuming true Eg = {EG_SI_EV} eV, If = {I_FORWARD*1e3:.2f} mA, n = {IDEALITY_N})")
    return out_path


if __name__ == "__main__":
    main()
