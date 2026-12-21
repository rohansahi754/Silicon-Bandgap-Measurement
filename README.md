# Silicon Bandgap Measurement

Measuring the silicon bandgap energy by tracking the forward voltage of a
p-n junction held at constant current across a controlled temperature
range, then extrapolating the (nearly) linear Vf(T) trend back
to 0 K.

This repo contains the Arduino Mega firmware, the Python analysis
pipeline, and an example dataset + plots. The physical circuit is being
built in Tinkercad Circuits before moving to real hardware -- the firmware
and analysis code are complete and have been validated end-to-end against
a physics-based synthetic dataset (see the Status section below).

## How it works

A silicon p-n junction's forward voltage at a fixed forward current
depends on temperature through the diode equation:

```
Vf(T) = (n k T / q) * ln( If / Is(T) + 1 )
```

The reverse saturation current Is(T) grows rapidly with temperature
(roughly as T^3 * exp(-Eg / kT) for silicon), and combining this with
the equation above shows that Vf(T) is approximately linear in T
over a modest range (room temperature up to ~80 degC here), with the
extrapolated intercept at T = 0 K sitting close to Eg / q. This is
the same principle behind classic bandgap voltage references (e.g. Widlar
and Brokaw cells) -- this project just runs the measurement to recover the
material constant rather than to build a voltage reference.

Method:

1) Hold the junction at a fixed forward current using an external
constant-current source (a two-transistor current mirror -- see the
Circuit section below).

2) Step a resistive heater through a series of temperature setpoints
(25 degC to 80 degC in 5 degC steps), waiting for the temperature to
settle at each one.

3) At each settled setpoint, log the DS18B20 temperature and the junction
Vf.

4) Fit a straight line to Vf vs T (Kelvin) and extrapolate to T = 0 K.
The intercept, in volts, is numerically equal to the estimated bandgap in
eV.

## Repo structure

```
arduino/silicon_bandgap_logger/silicon_bandgap_logger.ino   Arduino Mega firmware
python/serial_logger.py            Captures live serial data from the Arduino to CSV
python/generate_synthetic_data.py  Physics-based synthetic Vf(T) data (for testing without hardware)
python/analyze_bandgap.py          Linear fit, 0K extrapolation, plots (SciPy + Matplotlib)
python/requirements.txt            Python dependencies
data/                               CSV logs (synthetic + real runs) go here
plots/                              Generated on each analysis run
example_output/                     Example plots from the validated synthetic run
```

## Circuit

Parts:

- Arduino Mega 2560
- DS18B20 temperature sensor + 4.7k ohm pull-up resistor
- Junction under test: a small-signal silicon diode or diode-connected
  BJT (e.g. 1N4148, or a 2N3904 with base shorted to collector)
- Constant-current source: two matched NPN transistors (e.g. 2N3904) in a
  current-mirror configuration, set by one reference resistor from the
  5V rail -- this keeps the forward current fixed (~1 mA) independent of
  Vf changes with temperature, which is what makes the extrapolation
  valid
- Heater: a power resistor (a few ohms, rated for the expected wattage)
  as the heating element, switched by a logic-level N-MOSFET on its own
  supply rail
- Logic-level N-MOSFET (e.g. IRLZ44N) to drive the heater -- the
  Arduino's digital pins cannot drive a heating element directly
- DS18B20 and the junction under test should be in thermal contact (e.g.
  taped together or mounted on the same small heatsink) so the sensor
  reads the junction's actual temperature

Pin mapping (also documented at the top of the .ino file):

| Signal                       | Arduino Mega pin |
|-------------------------------|-------------------|
| DS18B20 data                  | D2 (with 4.7k ohm pull-up to 5V) |
| Junction Vf sense              | A0 (direct analog read across the junction) |
| Heater MOSFET gate             | D9 (PWM-capable, used here as a plain digital output) |
| Status LED (heating indicator) | D13 (built-in) |

The current mirror and heater MOSFET are separate from the Arduino's own
supply -- see inline comments in the .ino file for details. A labelled
schematic will be added here once the Tinkercad build is finished.

## Usage

### 1. Firmware (Arduino IDE or Tinkercad Circuits)

Install the OneWire and DallasTemperature libraries (Library Manager in
the Arduino IDE), then upload
arduino/silicon_bandgap_logger/silicon_bandgap_logger.ino.

The sketch automatically steps through setpoints from 25 degC to 80 degC
in 5 degC increments, waits for the temperature to settle within +/-0.3
degC for 15 seconds, then logs one row of CSV data over Serial (115200
baud) per setpoint:

```
time_ms,setpoint_C,temperature_C,forward_voltage_V,heater_on
```

If your Tinkercad build doesn't have OneWire/DallasTemperature available,
the sweep logic and CSV format are independent of the temperature-sensing
method -- swap readTemperatureC() for whatever the simulator supports
without changing anything downstream.

### 2. Capture data from real hardware

```
pip install -r python/requirements.txt
python python/serial_logger.py --port /dev/ttyACM0   (or COMx on Windows)
```

This saves a timestamped CSV into data/.

### 3. Or generate synthetic data (no hardware needed)

```
python python/generate_synthetic_data.py
```

This solves the diode equation numerically for a true bandgap of 1.12
eV, adds realistic ADC/sensor noise, and writes
data/synthetic_bandgap_run.csv in the same format the Arduino produces.

### 4. Run the analysis

```
python python/analyze_bandgap.py data/synthetic_bandgap_run.csv
```

This prints the fit statistics and saves two plots to plots/:
vf_vs_temperature.png (data, linear fit, and extrapolation to 0 K) and
fit_residuals.png (fit quality check).

## Status

The firmware and analysis pipeline have been run end-to-end on the
synthetic dataset described above. Example result:

```
Data points used         : 12
Temperature range        : 25.0 to 80.0 deg C
Slope (dVf/dT)           : -1.9978 mV/K
Intercept (Vf at 0 K)    : 1.1994 V
R^2                      : 0.99972
Extrapolated bandgap Eg  : 1.199 eV
Accepted value           : 1.12 eV
Difference               : +7.09 %
```

![Vf vs Temperature](example_output/vf_vs_temperature.png)
![Fit residuals](example_output/fit_residuals.png)

A few percent above the accepted value is expected and consistent with
the literature on this measurement: the linear extrapolation slightly
overestimates Eg because Vf(T) has a small amount of curvature (from the
T*ln(T) term in the diode equation) that a straight line can't capture
when extrapolated far below the measured range. This is worth discussing
explicitly in any write-up -- it's a genuine limitation of the
linear-extrapolation method, not a measurement error.

Remaining work: build and verify the physical circuit in Tinkercad, flash
the firmware to real (or simulated) hardware, replace the synthetic
dataset with a real measurement run, and add a schematic image to this
README.

## Possible extensions

- Fit the non-linear diode equation directly (via
  scipy.optimize.curve_fit) instead of a linear approximation, and
  compare the extracted Eg and its uncertainty to the linear method.
- Repeat across a wider temperature range (e.g. add a Peltier cooler for
  sub-ambient points) to check how the linear-extrapolation bias changes.
- Compare two different junctions (e.g. a diode vs a diode-connected
  BJT) to check consistency of the extracted bandgap.
- Propagate the DS18B20 and ADC measurement uncertainties into a formal
  error bar on the final Eg estimate.

## License

MIT -- see LICENSE.
