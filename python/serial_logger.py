"""
serial_logger.py
-----------------
Connects to the Arduino Mega over USB serial, reads the CSV stream produced
by arduino/silicon_bandgap_logger/silicon_bandgap_logger.ino, and saves it
to a timestamped CSV file in data/.

Usage:
    python serial_logger.py --port COM5
    python serial_logger.py --port /dev/ttyACM0 --baud 115200

Only needed once you're logging from real hardware. For developing /
testing the analysis pipeline without the physical circuit built yet,
use generate_synthetic_data.py instead.
"""

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

try:
    import serial
except ImportError:
    sys.exit(
        "pyserial is required for live logging.\n"
        "Install it with: pip install pyserial"
    )

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def main() -> None:
    parser = argparse.ArgumentParser(description="Log Vf(T) data from the Arduino over serial.")
    parser.add_argument("--port", required=True, help="Serial port, e.g. COM5 or /dev/ttyACM0")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (must match the sketch)")
    parser.add_argument(
        "--out",
        default=None,
        help="Output CSV path (default: data/bandgap_run_<timestamp>.csv)",
    )
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_path = Path(args.out) if args.out else DATA_DIR / f"bandgap_run_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"

    print(f"Connecting to {args.port} @ {args.baud} baud...")
    with serial.Serial(args.port, args.baud, timeout=5) as ser, out_path.open("w", newline="") as f:
        writer = csv.writer(f)
        header_written = False
        print(f"Logging to {out_path}. Press Ctrl+C to stop once the sweep finishes.")

        try:
            while True:
                raw = ser.readline().decode("utf-8", errors="ignore").strip()
                if not raw:
                    continue

                fields = raw.split(",")

                if not header_written:
                    # First non-empty line from the Arduino is expected to be the CSV header.
                    writer.writerow(fields)
                    header_written = True
                    print("Header:", raw)
                    continue

                writer.writerow(fields)
                f.flush()
                print(raw)
        except KeyboardInterrupt:
            print(f"\nStopped. Data saved to {out_path}")


if __name__ == "__main__":
    main()
