"""
analyze_bandgap.py
--------------------
Loads a Vf(T) CSV log (from the Arduino via serial_logger.py, or from
generate_synthetic_data.py), fits a straight line to Vf vs T, and
extrapolates it to T = 0 K to estimate the silicon bandgap.

Why extrapolating to 0 K gives the bandgap:
    For a p-n junction at fixed forward current, the diode equation
    combined with the temperature dependence of the saturation current
    means Vf(T) is approximately linear over a modest temperature range,
    and the linear trend's intercept at T = 0 K sits close to Eg/q. This
    is the same principle used in real bandgap voltage references
    (e.g. the classic Widlar / Brokaw cells). See README.md for the full
    derivation and circuit description.

Usage:
    python analyze_bandgap.py path/to/data.csv
    python analyze_bandgap.py                      # defaults to data/synthetic_bandgap_run.csv

Outputs:
    - Printed fit summary (slope, intercept, R^2, standard errors,
      extrapolated bandgap estimate)
    - plots/vf_vs_temperature.png   (data + linear fit + extrapolation to 0K)
    - plots/fit_residuals.png       (residuals vs temperature, to check fit quality)
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA = REPO_ROOT / "data" / "synthetic_bandgap_run.csv"
PLOTS_DIR = REPO_ROOT / "plots"

ACCEPTED_EG_SI_EV = 1.12  # commonly quoted accepted value at low temperature


def load_data(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    required = {"temperature_C", "forward_voltage_V"}
    missing = required - set(df.columns)
    if missing:
        sys.exit(f"CSV is missing required column(s): {missing}. Found columns: {list(df.columns)}")

    df["temperature_K"] = df["temperature_C"] + 273.15
    return df


def fit_and_extrapolate(df: pd.DataFrame):
    """Linear regression of Vf on T (in Kelvin), using SciPy."""
    result = stats.linregress(df["temperature_K"], df["forward_voltage_V"])

    # Extrapolated Vf at T = 0 K is just the intercept.
    vf_at_0k = result.intercept
    eg_estimate_ev = vf_at_0k  # numerically, Eg[eV] = q * V[V] / q -> same number as V

    predicted = result.intercept + result.slope * df["temperature_K"]
    residuals = df["forward_voltage_V"] - predicted

    return result, eg_estimate_ev, predicted, residuals


def make_plots(df, result, eg_estimate_ev, predicted, residuals, out_dir: Path):
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)

    # --- Vf vs T with fit + extrapolation to 0 K ---
    fig, ax = plt.subplots(figsize=(7, 5))
    t_data = df["temperature_K"]
    t_extrap = np.linspace(0, t_data.max() * 1.05, 200)

    ax.scatter(t_data, df["forward_voltage_V"], color="#1f77b4", label="Measured $V_f$", zorder=3)
    ax.plot(
        t_extrap,
        result.intercept + result.slope * t_extrap,
        color="#d62728",
        linestyle="--",
        label=f"Linear fit (extrapolated), $R^2$={result.rvalue**2:.4f}",
        zorder=2,
    )
    ax.axvline(0, color="grey", linewidth=0.8)
    ax.scatter([0], [eg_estimate_ev], color="#d62728", marker="x", s=80, zorder=4,
               label=f"$V_f(0K)$ estimate = {eg_estimate_ev:.3f} eV")
    ax.axhline(ACCEPTED_EG_SI_EV, color="green", linestyle=":", linewidth=1,
               label=f"Accepted $E_g$ = {ACCEPTED_EG_SI_EV} eV")

    ax.set_xlabel("Temperature, T (K)")
    ax.set_ylabel("Forward voltage, $V_f$ (V)")
    ax.set_title("Silicon p-n junction $V_f$ vs T, extrapolated to 0 K")
    ax.legend(loc="best", fontsize=9)
    ax.set_xlim(left=0)
    fig.tight_layout()
    fig.savefig(out_dir / "vf_vs_temperature.png", dpi=200)
    plt.close(fig)

    # --- Residuals plot ---
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.axhline(0, color="grey", linewidth=0.8)
    ax.scatter(df["temperature_K"], residuals * 1000, color="#9467bd")
    ax.set_xlabel("Temperature, T (K)")
    ax.set_ylabel("Residual, $V_{f,meas} - V_{f,fit}$ (mV)")
    ax.set_title("Fit residuals vs temperature")
    fig.tight_layout()
    fig.savefig(out_dir / "fit_residuals.png", dpi=200)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Extract the silicon bandgap from a Vf(T) log via linear extrapolation to 0 K.")
    parser.add_argument("csv_path", nargs="?", default=str(DEFAULT_DATA), help="Path to the Vf(T) CSV log")
    parser.add_argument("--out-dir", default=str(PLOTS_DIR), help="Directory to save plots into")
    args = parser.parse_args()

    csv_path = Path(args.csv_path)
    if not csv_path.exists():
        sys.exit(
            f"No data file found at {csv_path}.\n"
            "Run generate_synthetic_data.py first to create example data, "
            "or point this script at a real log from serial_logger.py."
        )

    df = load_data(csv_path)
    result, eg_estimate_ev, predicted, residuals = fit_and_extrapolate(df)

    n = len(df)
    r_squared = result.rvalue ** 2
    rmse_mv = np.sqrt(np.mean(residuals ** 2)) * 1000
    pct_error = 100 * (eg_estimate_ev - ACCEPTED_EG_SI_EV) / ACCEPTED_EG_SI_EV

    print("=" * 60)
    print(f"Data points used         : {n}")
    print(f"Temperature range        : {df['temperature_C'].min():.1f} to {df['temperature_C'].max():.1f} deg C")
    print(f"Slope (dVf/dT)           : {result.slope*1000:.4f} mV/K  (stderr {result.stderr*1000:.4f} mV/K)")
    print(f"Intercept (Vf at 0 K)    : {result.intercept:.4f} V  (stderr {result.intercept_stderr:.4f} V)")
    print(f"R^2                      : {r_squared:.5f}")
    print(f"RMS residual             : {rmse_mv:.3f} mV")
    print("-" * 60)
    print(f"Extrapolated bandgap Eg  : {eg_estimate_ev:.3f} eV")
    print(f"Accepted value           : {ACCEPTED_EG_SI_EV} eV")
    print(f"Difference               : {pct_error:+.2f} %")
    print("=" * 60)

    make_plots(df, result, eg_estimate_ev, predicted, residuals, Path(args.out_dir))
    print(f"Plots saved to {args.out_dir}/")


if __name__ == "__main__":
    main()
